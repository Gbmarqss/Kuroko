"""Segunda passada para SFX pequenos que o detector não pega na página inteira.

Duas fontes de candidatos, depois uma checagem forte de OCR:
1. Detector em blocos da página ampliados 2x (texto pequeno vira texto "normal" para o modelo).
2. Detecção de linhas do próprio OCR na página, em faixas.
Só entra o que não encosta em item já existente e cuja leitura parece palavra latina de verdade
(SFX japonês e textura viram lixo de baixa confiança e são descartados).
"""
import re
from PIL import Image, ImageOps
from .detect import detect
from .ocr import ocr_crop, ocr_best

TILE, OVER, ZOOM = 600, 150, 2.0


def _overlap(a, b):
    iw = max(0, min(a[2], b[2]) - max(a[0], b[0])); ih = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return iw * ih / max(1, min((a[2]-a[0])*(a[3]-a[1]), (b[2]-b[0])*(b[3]-b[1])))


def _merge(boxes, gap=12):
    """Junta caixas vizinhas (letras de um mesmo SFX costumam vir separadas)."""
    boxes = [list(b) for b in boxes]; changed = True
    while changed:
        changed = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0]-gap < b[2] and b[0]-gap < a[2] and a[1]-gap < b[3] and b[1]-gap < a[3]:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]), max(a[4], b[4])]
                    boxes.pop(j); changed = True; break
            if changed: break
    return boxes


def _tiles(w, h):
    ys = list(range(0, max(1, h - OVER), TILE - OVER)); xs = list(range(0, max(1, w - OVER), TILE - OVER))
    for y in ys:
        for x in xs:
            yield x, y, min(w, x + TILE), min(h, y + TILE)


def candidates(img: Image.Image):
    """Devolve [(caixa, nota do detector)]; nota 0 = veio só do OCR."""
    out = []
    for x0, y0, x1, y1 in _tiles(img.width, img.height):
        t = img.crop((x0, y0, x1, y1)); t = t.resize((int(t.width*ZOOM), int(t.height*ZOOM)), Image.LANCZOS)
        for d in detect(t, threshold=0.25):
            if d["label"] == "bubble":
                continue
            b = d["box"]
            out.append([int(x0 + b[0]/ZOOM), int(y0 + b[1]/ZOOM), int(x0 + b[2]/ZOOM), int(y0 + b[3]/ZOOM), d["score"]])
    step = 700
    for y in range(0, img.height, step - 100):
        r = ocr_crop(img.crop((0, y, img.width, min(img.height, y + step))), (0, y))
        out += [s["box"] + [0.0] for s in r["segments"] if s["conf"] >= 0.7]
    return _merge(out)


def looks_like_sfx(r, min_conf=0.8):
    letters = re.sub(r"[^A-Z]", "", r["text"].upper())
    if not (3 <= len(letters) <= 24) or r["conf"] < min_conf:
        return False
    body = re.sub(r"[\s!?.\-…~♥']", "", r["text"])
    if len(letters) < 0.85 * len(body):
        return False                       # muito número/símbolo: não é SFX
    return len(r["text"].split()) <= 4


ANGLES = [0, -15, 15, -30, 30, -45, 45, -75, 75]


def _unrotate(box, ang, rot_size, size, pad=30):
    """Caixa lida na imagem girada (+margem) -> caixa no recorte original."""
    import math
    t = math.radians(ang); cx2, cy2 = rot_size[0] / 2, rot_size[1] / 2; cx, cy = size[0] / 2, size[1] / 2
    pts = []
    for x, y in [(box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])]:
        dx, dy = x - pad - cx2, y - pad - cy2
        pts.append((cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [max(0, int(min(xs))), max(0, int(min(ys))), min(size[0], int(max(xs))), min(size[1], int(max(ys)))]


def read_sfx(crop: Image.Image):
    """SFX costuma vir inclinado e/ou contornado: lê em vários ângulos, normal e invertido,
    e vota no texto (soma das confianças). Devolve a leitura vencedora (caixas já no recorte) ou None."""
    votes, best = {}, {}
    for inv in (False, True):
        base = ImageOps.invert(crop) if inv else crop
        bg = "black" if inv else "white"
        for ang in ANGLES:
            rot = base.rotate(ang, expand=True, fillcolor=bg)
            r = ocr_crop(ImageOps.expand(rot, 30, fill=bg))
            if looks_like_sfx(r, 0.55):
                k = re.sub(r"[^A-Z!?]", "", r["text"].upper())
                votes[k] = votes.get(k, 0) + r["conf"]
                if r["conf"] > best.get(k, {"conf": 0})["conf"]:
                    segs = [dict(sg, box=_unrotate(sg["box"], ang, rot.size, crop.size)) for sg in r["segments"]]
                    best[k] = dict(r, segments=segs)
    if not votes:
        return None
    k = max(votes, key=votes.get)
    return best[k] if votes[k] >= 1.2 or best[k]["conf"] >= 0.8 else None


def letter_like(crop: Image.Image):
    """Quantas manchas do tamanho de letra (nas duas polaridades). Bolha/sombra dá 0-1."""
    import cv2, numpy as np
    a = np.array(crop.convert("L")); A = a.size
    _, bw = cv2.threshold(a, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    best = 0
    for im in (bw, 255 - bw):
        _, _, st, _ = cv2.connectedComponentsWithStats(im, 8)
        best = max(best, sum(1 for s in st[1:] if 0.003 * A < s[4] < 0.15 * A))
    return best


def find_small_sfx(img: Image.Image, existing_boxes, pad=6):
    """Devolve SFX novos: [{"box", "ocr"}]. ocr["text"] vazio = detector tem certeza de que há
    texto mas o OCR não leu (vai para a IA com visão / revisor com flag "sfx_ilegivel")."""
    found = []
    for c in candidates(img):
        b, score = c[:4], c[4]
        if any(_overlap(b, e) > 0.2 for e in existing_boxes + [f["box"] for f in found]):
            continue
        w, h = b[2]-b[0], b[3]-b[1]
        if w * h < 120 or w * h > 0.05 * img.width * min(img.height, 1.6 * img.width) or min(w, h) < 8:
            continue
        cx0, cy0 = max(0, b[0]-pad), max(0, b[1]-pad)
        crop = img.crop((cx0, cy0, min(img.width, b[2]+pad), min(img.height, b[3]+pad)))
        r = ocr_crop(crop, (cx0, cy0))
        if not looks_like_sfx(r):
            r = read_sfx(crop.convert("RGB"))
            if r:   # caixas vieram no recorte: passa para a página
                r["segments"] = [dict(sg, box=[sg["box"][0] + cx0, sg["box"][1] + cy0, sg["box"][2] + cx0, sg["box"][3] + cy0])
                                 for sg in r["segments"]]
        if r:
            # a caixa do candidato pode ter engolido SFX japonês/arte vizinha: fica só onde há letra latina
            sg = [x["box"] for x in r["segments"] if re.search(r"[A-Za-z]{2,}", x["text"])] or [b]
            tb = [min(x[0] for x in sg), min(x[1] for x in sg), max(x[2] for x in sg), max(x[3] for x in sg)]
            found.append({"box": tb, "ocr": r, "score": score})
        elif score >= 0.4 and letter_like(crop) >= 4:
            found.append({"box": b, "ocr": {"text": "", "conf": 0.0, "flags": ["sfx_ilegivel"], "segments": []},
                          "score": score})
    return found
