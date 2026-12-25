"""OCR de coreano: RapidOCR 3 (PP-OCRv5, modelo coreano), linha a linha e sem o classificador de ângulo.

Com o classificador ligado, o RapidOCR vira parte do texto coreano de cabeça para baixo (acerto de 50% no teste
interno). O detector do próprio OCR separa as linhas e cada linha inteira é lida de uma vez."""
import re
import numpy as np
from PIL import Image

from .lang import HANGUL_RE

_eng = None


def _get():
    global _eng
    if _eng is None:
        import logging
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        _eng = RapidOCR(params={"Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                                "Rec.model_type": ModelType.MOBILE, "Global.log_level": "warning"})
    return _eng


def _linhas(arr):
    """Caixas das linhas de cima para baixo (palavras separadas da mesma linha são unidas)."""
    r = _get()(arr, use_det=True, use_cls=False, use_rec=False)
    cx = [] if r.boxes is None else [[float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max())]
                                    for b in np.asarray(r.boxes)]
    linhas = []
    for b in sorted(cx, key=lambda b: b[1] + b[3]):
        for l in linhas:
            if min(l[3], b[3]) - max(l[1], b[1]) > 0.5 * min(l[3] - l[1], b[3] - b[1]):
                l[:] = [min(l[0], b[0]), min(l[1], b[1]), max(l[2], b[2]), max(l[3], b[3])]; break
        else:
            linhas.append(b)
    return linhas


def _tinta(arr):
    """Quanto de letra há em cada pixel: distância da cor de fundo (vale para letra clara ou escura)."""
    d = np.abs(arr.astype(np.int16) - np.median(arr.reshape(-1, 3), axis=0)).max(axis=2)
    return d > max(24, 0.45 * np.percentile(d, 99.5))


def _separar(tinta, linhas):
    """O detector devolve linhas que se sobrepõem, ou duas numa caixa só: corta na altura com menos tinta e
    ajusta cada linha às suas letras, para a vizinha não entrar no recorte."""
    def dividir(x0, y0, x1, y1):
        r = tinta[y0:y1, x0:x1].sum(axis=1); n = y1 - y0
        meio = range(int(0.3 * n), int(0.7 * n))
        if n < 24 or not len(meio) or r.max() == 0:
            return [[x0, y0, x1, y1]]
        k = min(meio, key=lambda i: (r[i], abs(i - n / 2)))
        alt = lambda q: np.ptp(np.nonzero(q > 0.05 * r.max())[0]) + 1 if (q > 0.05 * r.max()).any() else 0
        if r[k] > 0.02 * r.max() or min(alt(r[:k]), alt(r[k:])) < 0.3 * n:
            return [[x0, y0, x1, y1]]
        return dividir(x0, y0, x1, y0 + k) + dividir(x0, y0 + k, x1, y1)

    H, W = tinta.shape
    ls = sorted(([max(0, int(a)), max(0, int(b)), min(W, int(c)), min(H, int(d))] for a, b, c, d in linhas), key=lambda l: l[1] + l[3])
    for a, b in zip(ls, ls[1:]):
        if b[1] < a[3]:
            ini, fim = (a[1] + a[3]) // 2, (b[1] + b[3]) // 2
            if fim > ini:
                r = tinta[ini:fim, min(a[0], b[0]):max(a[2], b[2])].sum(axis=1); m = np.nonzero(r == r.min())[0]
                a[3] = b[1] = ini + int(m[len(m) // 2])
    out = []
    for l in ls:
        if l[2] - l[0] < 4 or l[3] - l[1] < 4:
            continue
        for x0, y0, x1, y1 in dividir(*l):
            ys = np.nonzero(tinta[y0:y1, x0:x1].any(axis=1))[0]
            out.append([x0, y0 + int(ys[0]), x1, y0 + int(ys[-1]) + 1] if len(ys) else [x0, y0, x1, y1])
    return out


def ocr_crop_ko(crop: Image.Image, offset=(0, 0)):
    """Mesma saída de ocr.ocr_crop; segmentos em coordenadas da página."""
    f = 2.0 if crop.height < 400 else 1.0
    arr = np.array(crop.convert("RGB").resize((max(1, int(crop.width * f)), max(1, int(crop.height * f))), Image.LANCZOS))
    segs = []
    linhas = _separar(_tinta(arr), _linhas(arr) or [[0, 0, arr.shape[1], arr.shape[0]]])
    for x0, y0, x1, y1 in linhas:
        lin = arr[y0:y1, x0:x1]
        if min(lin.shape[:2]) < 4:
            continue
        p = max(2, int(0.12 * (y1 - y0)))          # margem com a cor da borda, não com a linha vizinha
        lin = np.pad(lin, ((p, p), (p, p), (0, 0)), mode="edge")
        r = _get()(lin, use_det=False, use_cls=False, use_rec=True)
        if r.txts and r.txts[0].strip():
            segs.append({"text": r.txts[0].strip(), "conf": round(float(r.scores[0]), 3),
                         "box": [int(x0 / f + offset[0]), int(y0 / f + offset[1]), int(x1 / f + offset[0]), int(y1 / f + offset[1])]})
    text = " ".join(s["text"] for s in segs)
    conf = round(float(np.mean([s["conf"] for s in segs])), 3) if segs else 0.0
    return {"text": text, "conf": conf, "flags": sinais(text, conf), "segments": segs}


def sinais(text, conf):
    """Leitura duvidosa: vai com o recorte para a IA conferir."""
    out = []
    if not text:
        out.append("vazio")
    if conf < 0.7:
        out.append("confianca_baixa")
    corpo = re.sub(r"[\s.…!?,~\-'\"♥♡]", "", text)
    if corpo and len(HANGUL_RE.findall(corpo)) < 0.5 * len(corpo):
        out.append("muitos_simbolos")
    return out
