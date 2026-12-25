"""Identificação de fonte por visão computacional (sem IA).

Para cada palavra lida pelo OCR com boa confiança:
  1. recorta a palavra original e binariza;
  2. renderiza a mesma palavra em cada fonte candidata;
  3. compara forma (sobreposição dos pixels), proporção largura/altura e espessura do traço.
A fonte com melhor nota média vence. O resultado vai para a bíblia da obra e é
reaproveitado nos próximos capítulos (não precisa identificar de novo).
"""
import re
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from fontTools.ttLib import TTFont
from .texto import Fonte
from . import fundo

FONTS = Path(__file__).resolve().parent / "fonts"
PT_CHARS = "ÃÁÂÀÉÊÍÓÔÕÚÇãáâàéêíóôõúç"
H = 48  # altura normalizada


@lru_cache(None)
def library():
    """Fontes da pasta que têm todos os acentos do português."""
    ok = []
    for f in sorted(FONTS.glob("*.ttf")):
        cmap = TTFont(str(f), fontNumber=0, lazy=True).getBestCmap() or {}
        if all(ord(c) in cmap for c in PT_CHARS + "!?.,'"):
            ok.append(str(f))
    return ok


def _binarize(gray):
    _, m = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if (m > 0).mean() > 0.5:          # garante: traço = 1
        m = 255 - m
    return (m > 0).astype(np.uint8)


def fill_outline(mask):
    """Texto contornado (letra clara com borda escura): o binário pega só a borda.
    Preenche os 'buracos' fechados; se a área cresce muito, era contorno -> usa a forma cheia."""
    m = mask.astype(np.uint8)
    pad = cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    flood = pad.copy(); h, w = flood.shape
    cv2.floodFill(flood, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 1)
    holes = (flood == 0)[1:-1, 1:-1]
    filled = m | holes.astype(np.uint8)
    outlined = filled.sum() > 1.7 * max(1, m.sum())
    return (filled if outlined else m), outlined


def _tight(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _stroke(mask):
    """Espessura média do traço relativa à altura (transformada de distância)."""
    d = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 3)
    v = d[mask > 0]
    return 2 * float(np.median(v)) / mask.shape[0] if len(v) else 0


@lru_cache(4096)
def _render(font_path, word):
    return _tight((Fonte(font_path, 96).mascara(word) > 127).astype(np.uint8))


def _norm(mask):
    h, w = mask.shape
    return cv2.resize(mask.astype(np.uint8), (max(1, int(w * H / h)), H), interpolation=cv2.INTER_AREA)


def score(orig_mask, font_path, word):
    r = _render(font_path, word)
    if r is None:
        return -9
    o, rr = _norm(orig_mask), _norm(r)
    aspect = abs(np.log(o.shape[1] / rr.shape[1]))
    rr = cv2.resize(rr, (o.shape[1], H), interpolation=cv2.INTER_AREA)
    k = np.ones((3, 3), np.uint8)
    od, rd = cv2.dilate(o, k), cv2.dilate(rr, k)  # tolera pequenos desalinhamentos
    iou = (od & rd).sum() / max(1, (od | rd).sum())
    so, sr = _stroke(orig_mask), _stroke(r)
    stroke = abs(np.log((so + 1e-3) / (sr + 1e-3)))
    return iou - 0.6 * aspect - 0.4 * stroke


def word_samples(page_img, item, min_conf=0.6, fixed_text=None):
    """Palavras confiáveis do item (texto em caixa alta + máscara do recorte original).
    Se o OCR foi ruim mas a IA já corrigiu o texto (fixed_text) e há uma linha só,
    compara a linha inteira com o texto corrigido -> reaproveita a revisão, sem IA extra."""
    gray = np.array(page_img.convert("L"))
    out = []
    segs = item.get("segments", [])
    if fixed_text and len(segs) == 1 and segs[0]["conf"] < min_conf:
        x0, y0, x1, y1 = segs[0]["box"]
        m, _ = fill_outline(_binarize(gray[y0:y1, x0:x1]))
        m = _tight(m)
        return [(fixed_text.upper(), m)] if m is not None else []
    for s in item.get("segments", []):
        letters = re.sub(r"[^A-Za-z'!?.,]", "", s["text"])
        if s["conf"] < min_conf or len(re.sub(r"[^A-Za-z]", "", letters)) < 3:
            continue
        x0, y0, x1, y1 = s["box"]
        m, _ = fill_outline(_binarize(gray[y0:y1, x0:x1]))
        m = _tight(m)
        if m is not None and m.shape[0] > 8:
            out.append((letters.upper(), m))
    return out


# Fontes de leitura para balão de fala. Display pesadas (LuckiestGuy, Bowlby, Marker...)
# ficam para título/SFX: letrista nunca usa em diálogo, e o comparador às vezes as prefere
# porque a página escaneada engrossa o traço.
# (Shantell Sans saiu: as maiúsculas dela parecem minúsculas em tamanho pequeno.)
DIALOGUE_FONTS = {"ComicNeue-Bold.ttf", "ComicRelief-Bold.ttf", "Kalam-Bold.ttf", "PatrickHand-Regular.ttf",
                  "PatrickHandSC-Regular.ttf", "ShortStack-Regular.ttf", "ComingSoon-Regular.ttf",
                  "ArchitectsDaughter-Regular.ttf", "Schoolbell-Regular.ttf", "Sniglet-ExtraBold.ttf"}


def match_item(page_img, item, top=3, fixed_text=None):
    samples = word_samples(page_img, item, fixed_text=fixed_text)
    if not samples:
        return None
    totals = {}
    cands = library()
    if item.get("kind") == "text_bubble":
        cands = [f for f in cands if Path(f).name in DIALOGUE_FONTS] or cands
    for fp in cands:
        totals[fp] = float(np.mean([score(m, fp, w) for w, m in samples]))
    best = sorted(totals.items(), key=lambda kv: -kv[1])[:top]
    h = float(np.median([m.shape[0] for _, m in samples]))  # altura da amostra em px (evidência)
    return [{"font": Path(f).name, "score": round(s, 3), "h": h} for f, s in best]


def _letter_like(mask, H):
    n, _, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    return sum(1 for k in range(1, n)
               if 0.45 * H <= st[k, 3] <= 1.05 * H and st[k, 2] <= 1.2 * H and st[k, 4] > 0.05 * H * H)


def text_style(page_img, item):
    """Cor do texto e contorno. Conta blocos do tamanho de uma letra em escuro e em claro:
    se as 'letras' são claras, é texto branco com contorno escuro."""
    st = fundo.estilo(np.asarray(page_img), item["box"], item.get("kind") == "text_bubble")      # fundo liso escuro ou colorido: mantém a cor original
    if st:
        return st
    g = np.array(page_img.convert("L"))
    dark_votes = bright_votes = 0
    for s in item.get("segments") or [{"box": item["box"]}]:
        x0, y0, x1, y1 = s["box"]; reg = g[y0:y1, x0:x1]
        if reg.size == 0:
            continue
        _, dark = cv2.threshold(reg, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        H = min(y1 - y0, x1 - x0) if (y1 - y0) > 1.8 * (x1 - x0) else y1 - y0   # texto vertical
        dark_votes += _letter_like(dark, H); bright_votes += _letter_like(1 - dark, H)
    if item.get("kind") == "text_bubble":
        # balão branco => letra preta (o voto erra em letra fina/inclinada)
        x0, y0, x1, y1 = item["box"]
        if np.median(g[y0:y1, x0:x1]) > 200:
            return {"fill": "black", "stroke": "white", "outlined": False}
    if bright_votes > dark_votes:
        return {"fill": "white", "stroke": "black", "outlined": True}
    return {"fill": "black", "stroke": "white", "outlined": False}


DEFAULTS = {"dialogue": "ComicNeue-Bold.ttf", "caption": "LeagueGothic.ttf", "caption_outlined": "Anton-Regular.ttf"}


def sem_original(item):
    """Caixa criada à mão onde não havia texto: não há letra para comparar."""
    return bool(item.get("novo")) and not (item.get("ocr") or "").strip()


def style_class(item, style):
    if item["kind"] == "text_bubble" or sem_original(item):
        return "dialogue"
    return "caption_outlined" if style["outlined"] else "caption"


def resolve_fonts(pages, imgs, review, bible=None, min_score=0.2):
    """Fonte + estilo para cada item a traduzir. Ordem de prioridade:
    fonte da bíblia (capítulos anteriores) > vencedora da classe no capítulo > padrão. Máx. 3 fontes."""
    bible_fonts = (bible or {}).get("fonts", {})
    per_item, votes = {}, {}
    for p in pages:
        for it in p["items"]:
            r = review.get((p["page"], it["id"]))
            if not r or r["action"] != "translate":
                continue
            st = text_style(imgs[p["page"]], it); cls = style_class(it, st)
            # fonte já conhecida pela bíblia: não precisa comparar de novo
            m = None if cls in bible_fonts or sem_original(it) else match_item(imgs[p["page"]], it, fixed_text=r["ocr_fixed"])
            per_item[(p["page"], it["id"])] = {"style": st, "class": cls, "match": m}
            if m and m[0]["score"] >= min_score:
                w = min(1.0, m[0]["h"] / 30)   # amostra pequena = pouca evidência
                votes.setdefault(cls, {}).setdefault(m[0]["font"], 0.0)
                votes[cls][m[0]["font"]] += m[0]["score"] * w
    chapter = {c: max(v.items(), key=lambda kv: kv[1])[0] for c, v in votes.items()}
    for k, v in per_item.items():
        cls = v["class"]
        if cls in bible_fonts:
            v["font"], v["font_src"] = bible_fonts[cls], "bíblia"
        elif cls in chapter:
            # UMA fonte por tipo de texto no capítulo inteiro (fala, narração, texto contornado):
            # no máximo 3 fontes; consistência vale mais que o acerto isolado de um balão
            v["font"], v["font_src"] = chapter[cls], "voto do capítulo"
        else:
            v["font"], v["font_src"] = DEFAULTS[cls], "padrão"
    used_defaults = {v["class"]: v["font"] for v in per_item.values() if v["font_src"] == "padrão"}
    learned = {**used_defaults, **chapter, **bible_fonts}   # padrão também fica na bíblia: série consistente
    return per_item, learned
