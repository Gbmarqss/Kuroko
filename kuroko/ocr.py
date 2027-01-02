"""Etapa 5: OCR algorítmico por recorte (RapidOCR = modelos do PaddleOCR em ONNX), com nota de
confiança e sinais de 'leitura ruim'. Benchmark interno (cap. 27, pág. 11): bem melhor que o EasyOCR
em letreiramento de quadrinho (caixa alta, reticências, texto curto)."""
import re
import numpy as np
from PIL import Image
from . import linhas
from .lang import src, base, LAT

_eng = {}


def _get():
    """Inglês: RapidOCR 1.x (modelo testado no projeto). Outros idiomas latinos (pt, es, fr...):
    RapidOCR 3 com o modelo de reconhecimento do idioma, que lê acentos (VOCÊ, AÇÃO, MÃE)."""
    lang = base(src())
    if lang not in _eng:
        if lang in ("en", "ja"):
            from rapidocr_onnxruntime import RapidOCR
            e = _eng[lang] = RapidOCR(); e.use_angle_cls = e.use_cls = False      # (1.2 e 1.4) virava palavra curta de ponta-cabeça: "NOW!" saía "IMON"
        else:
            _eng[lang] = _V3(lang)
    return _eng[lang]


class _V3:
    """Adapta o RapidOCR 3 à saída do 1.x: ([(pts, texto, conf)], tempos)."""
    def __init__(self, lang):
        import logging
        from rapidocr import RapidOCR
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        self.eng = RapidOCR(params={"Rec.lang_type": lang, "Global.log_level": "warning"})

    def __call__(self, img):
        r = self.eng(img, use_cls=False)
        if r.boxes is None or r.txts is None:
            return [], None
        return [(b.tolist(), t, float(c)) for b, t, c in zip(r.boxes, r.txts, r.scores)], None


    def text_recognizer(self, imgs):
        r = self.eng.recognize_txt(imgs)
        return list(zip(r.txts, map(float, r.scores))), None


def _reconhecer(imgs):
    """[(texto, confiança)] de linhas já recortadas. O reconhecedor tem outro nome a partir do RapidOCR 1.3."""
    e = _get(); return [(r[0], float(r[1])) for r in (getattr(e, "text_recognizer", None) or e.text_rec)(imgs)[0]]


def _reading_order(res):
    """Agrupa caixas em linhas pela sobreposição vertical e lê cada linha da esquerda p/ direita."""
    items = sorted(res, key=lambda r: sum(p[1] for p in r[0]) / 4)
    lines = []
    for r in items:
        ys = [p[1] for p in r[0]]; cy = sum(ys) / 4; h = max(ys) - min(ys)
        for ln in lines:
            if abs(ln["cy"] - cy) < 0.5 * max(h, ln["h"]):
                ln["items"].append(r); break
        else:
            lines.append({"cy": cy, "h": h, "items": [r]})
    out = []
    for ln in sorted(lines, key=lambda l: l["cy"]):
        out += sorted(ln["items"], key=lambda r: min(p[0] for p in r[0]))
    return out


def _unir(res):
    """Texto da leitura em ordem. Palavra partida em duas caixas que se sobrepõem repete a letra do corte
    ("YES" + "S." -> "YES."): com a letra a mais, a IA pode tomar a fala por lixo de leitura."""
    out, ant = "", None
    for pts, t, _ in _reading_order(res):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]; cx = (min(xs), max(xs), min(ys), max(ys)); t = t.strip()
        if ant and t and out and out[-1].isalpha() and out[-1].upper() == t[0].upper():
            junto = min(ant[1], cx[1]) - max(ant[0], cx[0]); linha = min(ant[3], cx[3]) - max(ant[2], cx[2])
            if junto >= .45 * min(ant[1] - ant[0], cx[1] - cx[0]) and linha >= .6 * min(ant[3] - ant[2], cx[3] - cx[2]):
                t = t[1:]; out += t; ant = cx; continue
        if t:
            out += (" " if out else "") + t; ant = cx
    return out


def _caps(text):
    """Letreiramento de quadrinho é caixa alta: se a maioria for maiúscula, normaliza tudo."""
    letters = re.sub(rf"[^{LAT}]", "", text)
    if letters and sum(c.isupper() for c in letters) / len(letters) >= 0.5:
        return text.upper()
    return text


def _largo(crop):
    return crop.width > 7 * crop.height


def _por_partes(crop, offset):
    """Legenda de uma linha muito larga: o RapidOCR 1.x devolve vazio. Corta nos espaços entre palavras e lê cada parte."""
    g = np.asarray(crop.convert("L"), dtype=np.int16); W, H = crop.size
    m = max(2, H // 6); tinta = (np.abs(g[m:-m] - np.median(g)) > 60).sum(axis=0)      # sem a moldura de cima e de baixo
    vao = np.convolve(tinta, np.ones(max(3, H // 8)), "same"); partes, x = [], 0
    while W - x > 4 * H:
        ini, fim = x + 2 * H, x + 4 * H; k = np.nonzero(vao[ini:fim] == vao[ini:fim].min())[0]
        partes.append((x, ini + int(k[len(k) // 2]))); x = partes[-1][1]
    rs = [ocr_crop(crop.crop((a, 0, b, H)), (offset[0] + a, offset[1])) for a, b in partes + [(x, W)]]
    text = " ".join(r["text"] for r in rs if r["text"])
    conf = round(float(np.mean([r["conf"] for r in rs if r["text"]])), 3) if text else 0.0
    return {"text": text, "conf": conf, "flags": quality_flags(text, conf), "segments": [s for r in rs for s in r["segments"]]}


def ocr_crop(crop: Image.Image, offset=(0, 0)):
    """offset = posição do recorte na página; os segmentos voltam em coordenadas da página."""
    f = 2.0 if crop.height < 400 else 1.0
    big = crop.convert("RGB").resize((int(crop.width * f), int(crop.height * f)), Image.LANCZOS)
    res, _ = _get()(np.array(big))
    res = [(pts, txt, float(cf)) for pts, txt, cf in (res or [])]
    segs = []
    for pts, txt, cf in res:
        xs = [p[0] / f + offset[0] for p in pts]; ys = [p[1] / f + offset[1] for p in pts]
        segs.append({"text": _caps(txt), "conf": round(cf, 3),
                     "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]})
    if not segs and _largo(crop):
        return _por_partes(crop, offset)
    text = _caps(_unir(res))
    conf = float(np.mean([r[2] for r in res])) if res else 0.0
    return {"text": text, "conf": round(conf, 3), "flags": quality_flags(text, conf), "segments": segs}


def ocr_linhas(crop: Image.Image, offset=(0, 0)):
    """Leitura linha por linha (ver linhas.py), na mesma forma de ocr_crop."""
    conhecida = lambda t: len(t) >= 2 and t.isalpha() and _zipf(t) >= 4
    res = linhas.ler(crop, _reconhecer, conhecida); text = _caps(" ".join(t for _, t, _ in res))
    conf = round(float(np.mean([c for _, _, c in res])), 3) if res else 0.0
    segs = []
    for (x0, y0, x1, y1), t, c in res:             # com a folga das caixas do RapidOCR: a limpeza e o tamanho da letra contam com ela
        h = y1 - y0; cx = (x0 - .11 * h + offset[0], y0 - .06 * h + offset[1], x1 + .06 * h + offset[0], y1 + .12 * h + offset[1])
        segs.append({"text": _caps(t), "conf": round(c, 3), "box": [max(0, int(round(v))) for v in cx]})
    return {"text": text, "conf": conf, "flags": quality_flags(text, conf), "segments": segs}


def ler_recorte(crop: Image.Image, offset=(0, 0)):
    """A leitura por linha serve quase sempre. Texto torto ou sobre o desenho sai estranho nela: aí entram as outras."""
    if crop.height > 4 * crop.width and crop.height > 150 and (v := _em_pe(crop, offset)):
        return v
    r = ocr_linhas(crop, offset)
    if not suspicious(r):
        return r
    o = ocr_crop(crop, offset)
    if suspicious(o):
        o = ocr_best(crop, offset, first=o)
    nota = lambda r: (reading_score(r["text"]), r["conf"])
    return o if nota(o) > nota(r) and not (not r["text"] and re.fullmatch(r"[0oO.\s]+", o["text"])) else r      # "..." virava "000"


def _em_pe(crop, offset):
    """Frase deitada na lateral da página: lê virando o recorte para os dois lados. em_pe = giro (graus, sentido horário)
    em que ela foi escrita; a tradução é desenhada no mesmo sentido. None se não for texto assim."""
    lidas = [dict(ocr_linhas(crop.rotate(-g, expand=True)), em_pe=-g) for g in (90, -90)]; r = max(lidas, key=lambda r: reading_score(r["text"]))
    if reading_score(r["text"]) < 8 or r["conf"] < .6:
        return None
    (x, y), (w, h) = offset, crop.size
    return dict(r, segments=[{"text": r["text"], "conf": r["conf"], "box": [x, y, x + w, y + h]}])


ESTRANHO = re.compile(r"[△▲▽▼◁▷□■◇◆○●〇◯☆★∆∇√∞≠≈∧∨∩∪⊥∠<>\\{}|^_~`¬§¤¦]{1}(?=\w)")       # letra lida como desenho: "△TOH" era "HOLD"


def quality_flags(text, conf):
    """Sinais de que a leitura algorítmica saiu ruim (vai com recorte do texto para a IA)."""
    flags = []
    if not text:
        flags.append("vazio")
    if conf < 0.6:
        flags.append("confianca_baixa")
    letters = re.sub(rf"[^{LAT}]", "", text)
    body = re.sub(r"[\s.…!?,'\"~-]", "", text)
    if body and (len(letters) / len(body) < 0.6 or ESTRANHO.search(text)):
        flags.append("muitos_simbolos")
    if text.strip() and unknown_words(text):
        flags.append("palavra_desconhecida")
    return flags



ROMAJI = re.compile(r"^(?:(?:ky|gy|sh|ch|ny|hy|my|ry|by|py|ts|[kgsztdnhbpmyrwfj])?[aeiou]|n)+$")


def _zipf(w):
    try:
        from wordfreq import zipf_frequency
    except ImportError:
        return 9.0
    return zipf_frequency(w.lower().strip("'"), base(src()))


TWO = {"am", "an", "as", "at", "be", "by", "do", "go", "he", "if", "in", "is", "it", "me", "my",
       "no", "of", "on", "or", "so", "to", "up", "us", "we"}


def _split(w):
    """Divide palavra grudada em palavras conhecidas (FOUNDIT -> FOUND IT).
    Maximiza a soma de log-frequência: poucas palavras e frequentes vencem."""
    lw = w.lower(); n = len(lw); best = {0: (0.0, [])}
    for i in range(n):
        if i not in best:
            continue
        for j in range(i + 1, min(n, i + 20) + 1):
            part = lw[i:j]
            if len(part) == 1 and part not in ("a", "i"):
                continue
            if len(part) == 2 and part not in TWO:
                continue
            z = _zipf(part)
            if z < 3.0:
                continue
            sc = best[i][0] + (z - 8.0)
            if j not in best or sc > best[j][0]:
                best[j] = (sc, best[i][1] + [w[i:j]])
    parts = best.get(n, (0, []))[1]
    return parts if 2 <= len(parts) <= 6 else None


def fix_glued(text):
    """Sem IA: junta hifenização ("ACQUAIN- TANCE") e separa palavras grudadas do OCR."""
    text = re.sub(rf"([{LAT}]{{2,}})- ([{LAT}]{{2,}})", lambda m: m.group(1) + m.group(2)
                  if _zipf(m.group(1) + m.group(2)) >= 2.5 else m.group(0), text)
    if base(src()) != "en":
        return text           # separar palavra grudada usa a lista de palavras curtas do inglês
    def rep(m):
        w = m.group(0)
        if len(w) < 5 or _zipf(w) >= 2.3 or ROMAJI.match(w.lower()):
            return w          # palavra real ou nome japonês (UNOHANA) não se divide
        parts = _split(w)
        return " ".join(parts) if parts else w
    return re.sub(r"[A-Za-z][A-Za-z']{4,}", rep, text)


def unknown_words(text, extra=()):
    """Palavras que não existem em inglês (OCR provavelmente errou). Grito, nome japonês
    e palavra grudada passam (o modelo resolve no texto)."""
    out, extra = [], {e.lower() for e in extra}
    for w in re.findall(rf"[{LAT}']{{3,}}", fix_glued(text)):
        lw = w.lower().strip("'").removesuffix("'s")
        if lw in extra or len(set(lw)) <= 2 or re.fullmatch(r"(.)\1*(.)\2*(.)?\3*", lw):
            continue   # AAAH, HMMM, GRRR
        if ROMAJI.match(lw) or _zipf(lw) >= 2.3:
            continue
        out.append(w)
    return out


def ocr_alt(crop: Image.Image):
    """Segunda leitura com outro pré-processamento (3x + binarização Otsu). Serve de
    'segunda opinião' em texto para modelos que não aceitam imagem."""
    import cv2
    g = np.array(crop.convert("L").resize((crop.width * 3, crop.height * 3), Image.LANCZOS))
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    res, _ = _get()(cv2.cvtColor(b, cv2.COLOR_GRAY2RGB))
    return _caps(_unir(res or []))


VARIANTS = [(0, 2.0), (20, 1.0), (20, 3.0), (40, 2.0)]   # (margem branca, escala)


def reading_score(text):
    """Quanto da leitura são palavras reais: letras em palavras conhecidas - 2x desconhecidas."""
    if not re.search(rf"[{LAT}0-9?!]", text):
        return -1000            # leitura vazia nunca vence uma não vazia
    good = bad = 0
    for w in re.findall(rf"[{LAT}']+", fix_glued(text)):
        if len(w) < 3 or not unknown_words(w):
            good += len(w) if len(w) < 3 or _zipf(w) >= 3 else len(w) / 2       # "TOH" só parece nome japonês: vale menos que "HOLD"
        else:
            bad += len(w)
    return good - 2 * bad


def ocr_variant(crop: Image.Image, offset, pad, f, pb=False):
    """pb = em preto e branco puro: resolve letra inclinada e fina que as outras leituras trocam."""
    from PIL import ImageOps
    if pb:
        import cv2
        g = np.array(crop.convert("L").resize((int(crop.width * f), int(crop.height * f)), Image.LANCZOS))
        crop = Image.fromarray(cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]); big = crop.convert("RGB")
    else:
        big = ImageOps.expand(crop.convert("RGB"), pad, fill="white")
        big = big.resize((int(big.width * f), int(big.height * f)), Image.LANCZOS)
    res, _ = _get()(np.array(big))
    res = [(pts, txt, float(cf)) for pts, txt, cf in (res or [])]
    segs = []
    for pts, txt, cf in res:
        xs = [p[0] / f - pad + offset[0] for p in pts]; ys = [p[1] / f - pad + offset[1] for p in pts]
        segs.append({"text": _caps(txt), "conf": round(cf, 3),
                     "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]})
    text = _caps(_unir(res))
    conf = float(np.mean([r[2] for r in res])) if res else 0.0
    return {"text": text, "conf": round(conf, 3), "flags": quality_flags(text, conf), "segments": segs}


def ocr_best(crop: Image.Image, offset=(0, 0), first=None):
    """Leitura suspeita: tenta 5 pré-processamentos e fica com a que tem mais palavras reais.
    Custa só CPU (~5 OCRs a mais), e evita mandar imagem para a IA."""
    cands = ([first] if first else []) + [ocr_variant(crop, offset, p, f) for p, f in VARIANTS]
    nota = lambda r: (reading_score(r["text"]), r["conf"]); best = max(cands, key=nota); pb = ocr_variant(crop, offset, 0, 3.0, True)
    letras = lambda r: len(re.sub(rf"[^{LAT}]", "", r["text"]))       # a de preto e branco às vezes perde uma linha ou lê desenho
    return pb if nota(pb) > nota(best) and reading_score(pb["text"]) > 0 and letras(pb) >= min(.95 * letras(best), letras(best) - 1) else best


def suspicious(r):
    return bool(r["flags"]) or bool(unknown_words(r["text"]))
