"""Etapas 8-9: limpeza do texto original + encaixe do texto traduzido."""
import math, re
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from .lang import asiaticos
from PIL import Image, ImageDraw
from .texto import Fonte, _cor
from . import fundo, quebra, encaixe, reticula

FONTS = Path(__file__).resolve().parent / "fonts"
MIN_SIZE = 10


# ---------------------------------------------------------------- limpeza
@lru_cache(None)
def _lama():
    from .modelos import abrir
    return abrir("ogkalu/lama-manga-onnx-dynamic", "lama-manga-dynamic.onnx", "limpeza")


def lama_inpaint(arr, mask, ctx=48):
    """LaMa (checkpoint de mangá) só na janela em volta da máscara."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return arr
    H, W = mask.shape
    x0, y0 = max(0, xs.min() - ctx), max(0, ys.min() - ctx)
    x1, y1 = min(W, xs.max() + ctx), min(H, ys.max() + ctx)
    win, m = arr[y0:y1, x0:x1].astype(np.float32) / 255.0, (mask[y0:y1, x0:x1] > 0).astype(np.float32)
    h, w = m.shape; ph, pw = (8 - h % 8) % 8, (8 - w % 8) % 8
    win_p = np.pad(win, ((0, ph), (0, pw), (0, 0)), mode="edge"); m_p = np.pad(m, ((0, ph), (0, pw)))
    out = _lama().run(None, {"image": win_p.transpose(2, 0, 1)[None], "mask": m_p[None, None]})[0][0]
    out = out.transpose(1, 2, 0)[:h, :w]
    if out.max() > 1.5:   # alguns exports devolvem 0-255
        out = out / 255.0
    res = arr.copy()
    region = res[y0:y1, x0:x1]
    region[m > 0] = (np.clip(out, 0, 1) * 255).astype(np.uint8)[m > 0]
    return res


def clean_regions(item):
    """Fala: o texto todo. Texto livre: só palavras latinas lidas pelo OCR (preserva SFX japonês)."""
    if item["kind"] == "text_bubble":
        return [item["box"]]
    if asiaticos(item.get("ocr")):
        x0, y0, x1, y1 = item["box"]; mx, my = int(0.04 * (x1 - x0)) + 4, int(0.04 * (y1 - y0)) + 4
        return [[x0 - mx, y0 - my, x1 + mx, y1 + my]]
    segs = [s["box"] for s in item.get("segments", [])
            if len(re.sub(r"[^A-Za-z]", "", s["text"])) >= 2 and s["conf"] >= 0.3]
    return segs or [item["box"]]


def bubble_text_mask(arr, item, pad=3):
    """Só os traços das letras: componentes escuros que ficam dentro da caixa do texto.
    Traço que sai da caixa (contorno do balão, rabicho) não é apagado."""
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = item["box"]
    X0, Y0, X1, Y1 = max(0, x0 - 30), max(0, y0 - 30), min(W, x1 + 30), min(H, y1 + 30)
    g = cv2.cvtColor(arr[Y0:Y1, X0:X1], cv2.COLOR_RGB2GRAY)
    _, dark = cv2.threshold(g, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    n, lab, st, _ = cv2.connectedComponentsWithStats(dark, 8)
    keep = np.zeros_like(dark)
    bx0, by0, bx1, by1 = x0 - X0 - pad, y0 - Y0 - pad, x1 - X0 + pad, y1 - Y0 + pad
    for k in range(1, n):
        cx, cy, cw, ch = st[k, 0], st[k, 1], st[k, 2], st[k, 3]
        if cx >= bx0 and cy >= by0 and cx + cw <= bx1 and cy + ch <= by1:
            keep[lab == k] = 1
    keep = cv2.dilate(keep, np.ones((5, 5), np.uint8))
    # Retângulo do texto inteiro (pega a borda antisserrilhada das letras),
    # menos os traços que saem dele (contorno/rabicho), que ficam protegidos.
    rect = np.zeros_like(keep); rect[max(0, by0):by1, max(0, bx0):bx1] = 1
    outside = ((dark > 0) & (lab > 0) & (keep == 0)).astype(np.uint8)
    for k in range(1, n):
        cx, cy, cw, ch = st[k, :4]
        if cx >= bx0 and cy >= by0 and cx + cw <= bx1 and cy + ch <= by1:
            outside[lab == k] = 0
    outside = cv2.dilate(outside, np.ones((5, 5), np.uint8))
    white = (g > 200).astype(np.uint8)
    nw, wl = cv2.connectedComponents(white, 8)
    # componente branco que mais ocupa a caixa do texto = interior do balão
    ids, cnt = np.unique(wl[max(0, by0):by1, max(0, bx0):bx1], return_counts=True)
    cnt = cnt[ids > 0]; ids = ids[ids > 0]
    if len(ids):
        inner = (wl == ids[cnt.argmax()]).astype(np.uint8)
        cnts, _ = cv2.findContours(inner, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        inner = np.zeros_like(inner); cv2.drawContours(inner, cnts, -1, 1, -1)
        # pelos vãos entre os pontos da retícula o branco do balão vaza para o cenário: fica só o contorno do branco de verdade
        largo = cv2.morphologyEx(white & inner, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        nl, ll, sl, _ = cv2.connectedComponentsWithStats(largo, 8); toca = np.unique(ll[max(0, by0):by1, max(0, bx0):bx1])
        pts = np.argwhere(np.isin(ll, [k for k in toca if k and sl[k, 4] >= 60]))
        if len(pts) > 200:
            casca = np.zeros_like(inner); cv2.fillConvexPoly(casca, cv2.convexHull(pts[:, ::-1].astype(np.int32)), 1); inner &= casca
        rect = rect & inner
        keep = keep & cv2.dilate(inner, np.ones((5, 5), np.uint8))   # retícula fora do balão fica
    free = (rect > 0) & (keep == 0) & (outside == 0)
    if free.sum() and (g[free] > 200).mean() > 0.9:   # fundo liso: pode varrer o retângulo
        keep = np.maximum(keep, rect & (1 - outside))
    m = np.zeros((H, W), np.uint8); m[Y0:Y1, X0:X1] = keep * 255
    return m


def free_text_mask(arr, regions, pad=4):
    """Texto livre: componentes escuros contidos na região do texto + o miolo que eles fecham
    (letra branca contornada). Traço que sai da região (arte, SFX japonês) fica intacto."""
    H, W = arr.shape[:2]; m = np.zeros((H, W), np.uint8)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    for x0, y0, x1, y1 in regions:
        X0, Y0, X1, Y1 = max(0, x0 - 25), max(0, y0 - 25), min(W, x1 + 25), min(H, y1 + 25)
        g = gray[Y0:Y1, X0:X1]
        _, dark = cv2.threshold(g, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        n, lab, st, _ = cv2.connectedComponentsWithStats(dark, 8)
        keep = np.zeros_like(dark)
        bx0, by0, bx1, by1 = x0 - X0 - pad, y0 - Y0 - pad, x1 - X0 + pad, y1 - Y0 + pad
        for k in range(1, n):
            cx, cy, cw, ch = st[k, :4]
            if cx >= bx0 and cy >= by0 and cx + cw <= bx1 and cy + ch <= by1:
                keep[lab == k] = 1
        # letra branca contornada sobre fundo escuro (cabelo, sombra): o contorno gruda na arte,
        # então pega as manchas claras contidas na região e engorda até cobrir o contorno
        light = 1 - dark
        n2, lab2, st2, _ = cv2.connectedComponentsWithStats(light, 8)
        for k in range(1, n2):
            cx, cy, cw, ch = st2[k, :4]
            if cx >= bx0 and cy >= by0 and cx + cw <= bx1 and cy + ch <= by1 and st2[k, 4] >= 15:
                kk = max(7, int(0.2 * ch)) | 1          # contorno grosso em letra grande
                keep |= cv2.dilate((lab2 == k).astype(np.uint8), np.ones((kk, kk), np.uint8)) & 1
        # fecha o miolo das letras contornadas
        closed = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(keep); cv2.drawContours(filled, cnts, -1, 1, -1)
        filled = cv2.dilate(filled, np.ones((5, 5), np.uint8))
        rect_area = max(1, (x1 - x0) * (y1 - y0))
        if filled.sum() < 0.15 * rect_area:        # não achou as letras: usa o retângulo
            filled[max(0, by0):by1, max(0, bx0):bx1] = 1
        m[Y0:Y1, X0:X1] |= filled * 255
    return m


def _refazer(arr, item):
    """Balão com retícula: apaga as letras e continua o desenho dela. False se o balão não é desse tipo."""
    q = reticula.achar(arr, item["box"], item.get("bubble"))
    return q is not None and reticula.granulado(arr, q, item["box"]) and reticula.refazer(arr, q, item["box"])


def clean(img: Image.Image, item, style):
    arr = np.array(img); H, W = arr.shape[:2]
    f = fundo.analisar(arr, item["box"])
    if item["kind"] == "text_bubble" and f is not None and (f.colorido or not f.claro):     # balão escuro, colorido ou sobre cor
        if f.suave:
            fundo.apagar(arr, f, item["box"], balao=True)
            return Image.fromarray(arr), True
        if _refazer(arr, item):
            return Image.fromarray(arr), True
        return Image.fromarray(lama_inpaint(arr, free_text_mask(arr, [item["box"]]))), False
    if item["kind"] == "text_bubble":
        if _refazer(arr, item):        # claro com pontinhos ou listras
            return Image.fromarray(arr), True
        m = bubble_text_mask(arr, item)
        if f is not None and f.liso and fundo.degrade(f) > 6:               # claro, mas com degradê: uma cor só mancharia
            h, w = f.longe.shape; r = m[f.y0:f.y0 + h, f.x0:f.x0 + w] > 0
            arr[f.y0:f.y0 + h, f.x0:f.x0 + w][r] = f.cor[r].round().astype(np.uint8)
            m[f.y0:f.y0 + h, f.x0:f.x0 + w] = 0
            if not m.any():
                return Image.fromarray(arr), True
        ring = cv2.dilate(m, np.ones((7, 7), np.uint8)) - m
        bg = arr[(ring > 0) & (cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY) > 128)]
        arr[m > 0] = np.median(bg, axis=0).astype(np.uint8) if len(bg) else 255
        return Image.fromarray(arr), True
    mask = free_text_mask(arr, clean_regions(item))
    ring = cv2.dilate(mask, np.ones((9, 9), np.uint8)) - mask  # faixa logo em volta do texto
    bg = arr[ring > 0]; gray_bg = bg.mean(axis=1)
    plain = gray_bg.std() < 12 and np.median(gray_bg) > 200
    if f is not None and f.liso and fundo.degrade(f) > 6 and fundo.apagavel(f, item["box"]):
        fundo.apagar(arr, f, item["box"])
        return Image.fromarray(arr), True
    if plain:
        arr[mask > 0] = np.median(bg, axis=0).astype(np.uint8) if len(bg) else 255
        return Image.fromarray(arr), True
    if f is not None and f.liso and fundo.apagavel(f, item["box"]):            # narração sobre fundo liso escuro ou com degradê
        fundo.apagar(arr, f, item["box"])
        return Image.fromarray(arr), True
    return Image.fromarray(lama_inpaint(arr, mask)), False


# ---------------------------------------------------------------- área útil
def area_mask(img: Image.Image, item, vizinhos=(), folga=.08):
    """Máscara onde o texto pode ir.
    Fala: interior branco real do balão (flood fill a partir do texto), com margem.
    vizinhos: caixas dos outros textos que ainda serão desenhados (dois blocos no mesmo balão não se invadem).
    Texto livre: a região do texto original, um pouco mais larga."""
    H, W = img.height, img.width
    x0, y0, x1, y1 = item["box"]
    if item["kind"] == "text_bubble":
        g = np.array(img.convert("L"))
        bx0, by0, bx1, by1 = item.get("bubble") or [x0 - 40, y0 - 40, x1 + 40, y1 + 40]
        bx0, by0, bx1, by1 = max(0, bx0), max(0, by0), min(W, bx1), min(H, by1)
        sub = (g[by0:by1, bx0:bx1] > 200).astype(np.uint8)
        proprio = np.zeros_like(sub); proprio[max(0, y0 - by0):max(0, y1 - by0), max(0, x0 - bx0):max(0, x1 - bx0)] = 1
        for vx0, vy0, vx1, vy1 in vizinhos:
            c = np.s_[max(0, vy0 - by0):max(0, vy1 - by0), max(0, vx0 - bx0):max(0, vx1 - bx0)]
            sub[c] &= proprio[c]
        sub = cv2.morphologyEx(sub, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab = cv2.connectedComponents(sub, 8)
        cy, cx = (y0 + y1) // 2 - by0, (x0 + x1) // 2 - bx0
        cy, cx = min(max(cy, 0), sub.shape[0] - 1), min(max(cx, 0), sub.shape[1] - 1)
        k = lab[cy, cx]
        if k == 0:                  # interior não é branco: segue a cor a partir do meio do texto (já apagado)
            inner = fundo.interior(np.array(img), ((x0 + x1) // 2, (y0 + y1) // 2), (bx0, by0, bx1, by1)) & (1 - _tapar(sub.shape, vizinhos, proprio, bx0, by0))
        else:
            inner = (lab == k).astype(np.uint8)
        if inner.sum() < max(0.6 * (x1 - x0) * (y1 - y0), 0.88 * reticula.cheio(inner).sum()):        # picotado: pode ser retícula
            q = reticula.achar(np.array(img), item["box"], item.get("bubble"))
            if q is not None and reticula.granulado(np.array(img), q, item["box"]):
                m = np.zeros((H, W), np.uint8); h, w = q.dentro.shape; m[q.y0:q.y0 + h, q.x0:q.x0 + w] = q.dentro
                inner = m[by0:by1, bx0:bx1] & (1 - _tapar(sub.shape, vizinhos, proprio, bx0, by0))
            elif k == 0 and inner.sum() < 0.5 * (x1 - x0) * (y1 - y0):
                return _rect(H, W, item["box"]), (x0 + x1) // 2
        margin = max(4, int(folga * min(inner.shape)))
        inner = cv2.erode(inner, np.ones((margin, margin), np.uint8))
        m = np.zeros((H, W), np.uint8); m[by0:by1, bx0:bx1] = inner
        ys, xs = np.nonzero(m)
        return m, int(np.median(xs)) if len(xs) else (x0 + x1) // 2
    regs = clean_regions(item)
    ux0 = min(r[0] for r in regs); uy0 = min(r[1] for r in regs); ux1 = max(r[2] for r in regs); uy1 = max(r[3] for r in regs)
    w = ux1 - ux0; box = [int(ux0 - 0.08 * w), uy0 - 2, int(ux1 + 0.08 * w), uy1 + 2]
    return _rect(H, W, box), (ux0 + ux1) // 2


def _tapar(shape, vizinhos, proprio, bx0, by0):
    """Máscara dos blocos de texto vizinhos no mesmo balão, menos a área do próprio texto."""
    m = np.zeros(shape, np.uint8)
    for vx0, vy0, vx1, vy1 in vizinhos:
        m[max(0, vy0 - by0):max(0, vy1 - by0), max(0, vx0 - bx0):max(0, vx1 - bx0)] = 1
    return m & (1 - proprio)


def _rect(H, W, b):
    m = np.zeros((H, W), np.uint8)
    m[max(0, b[1]):min(H, b[3]), max(0, b[0]):min(W, b[2])] = 1
    return m


# ---------------------------------------------------------------- encaixe
@lru_cache(None)
def cap_ratio(font_path):
    return Fonte(font_path, 1).altura("H")


@lru_cache(None)
def _tres_pontos(font_path):
    """Nesta fonte o sinal "…" é bem mais estreito que três pontos soltos? Espremiam fala curta em balão estreito."""
    f = Fonte(font_path, 100); return f.largura("…") < .85 * f.largura("...")


def _riscar(img, f, linhas, cor, contorno, cor_contorno, giro=0, centro=None):
    """Desenha as linhas [(texto, x, y)]. giro em graus, sentido horário, em torno de centro."""
    if not giro:
        for texto, x, y in linhas:
            f.desenhar(img, x, y, texto, cor, contorno, cor_contorno)
        return
    cx, cy = centro; cs = [f.caixa(t, x, y, contorno) for t, x, y in linhas]
    r = int(max(((abs(X - cx)) ** 2 + (abs(Y - cy)) ** 2) ** 0.5 for c in cs for X in (c[0], c[2]) for Y in (c[1], c[3]))) + 4
    ox, oy = int(cx) - r, int(cy) - r; lado = 2 * r
    for c, esp in (((cor_contorno, contorno),) if contorno else ()) + ((cor, 0),):
        tela = np.zeros((lado, lado), np.uint8)
        for texto, x, y in linhas:
            m = f._mascara(texto, x - ox, y - oy, esp, lado, lado)
            if m:
                a, X, Y = m; alvo = tela[Y:Y + a.shape[0], X:X + a.shape[1]]; np.maximum(alvo, a, out=alvo)
        img.paste(_cor(c), (ox, oy), Image.fromarray(tela).rotate(-giro, Image.BICUBIC, center=(cx - ox, cy - oy)))


def girada(b, giro):
    """Caixa que envolve b depois de girada em torno do próprio centro."""
    if not giro:
        return list(b)
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; w, h = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2; a = math.radians(giro)
    W, H = abs(w * math.cos(a)) + abs(h * math.sin(a)), abs(w * math.sin(a)) + abs(h * math.cos(a))
    return [math.floor(cx - W), math.floor(cy - H), math.ceil(cx + W), math.ceil(cy + H)]


def _no_quadro(texto, font_path, quadro, tam, sobra=False, hifen=False):
    """Texto quebrado e centralizado num retângulo. None se não couber (sobra=True devolve assim mesmo)."""
    f = Fonte(font_path, tam); lh = max(1, int(tam * 1.12)); w, h = quadro[2] - quadro[0], quadro[3] - quadro[1]
    linhas = quebra.quebrar(texto, f, w, hifen); larg = [f.largura(l) for l in linhas]
    tinta = [f.caixa(l, 0, k * lh) for k, l in enumerate(linhas)] or [[0, 0, 0, 0]]      # a altura da letra desenhada, não a da linha
    alto, baixo = min(t[1] for t in tinta), max(t[3] for t in tinta)
    cabe = max(larg, default=0) <= w and baixo - alto <= h + 1
    if not cabe and not sobra:
        return None
    topo = (quadro[1] + quadro[3] - alto - baixo) / 2
    return [(l, quadro[0] + (w - g) / 2, int(topo + k * lh)) for k, (l, g) in enumerate(zip(linhas, larg))], cabe


def _maior_no_quadro(textos, font_path, quadro):
    """(texto, tamanho, separar sílabas): o maior tamanho em que o texto cabe no retângulo. A versão curta só entra se a
    completa não couber, e separar sílabas, só se a letra ficar bem maior com isso."""
    def maior(t, hifen):
        lo, hi = MIN_SIZE, max(MIN_SIZE, min(400, quadro[3] - quadro[1]))
        if not _no_quadro(t, font_path, quadro, lo, hifen=hifen):
            return 0
        while lo < hi:
            m = (lo + hi + 1) // 2
            lo, hi = (m, hi) if _no_quadro(t, font_path, quadro, m, hifen=hifen) else (lo, m - 1)
        return lo
    for t in textos:
        a, b = maior(t, False), maior(t, True)
        if a or b:
            return (t, b, True) if b > 1.8 * a else (t, a, False)
    return textos[0], MIN_SIZE, True


def _contorno(style, item, size):
    if style.get("sem_contorno"):
        return 0
    return max(2, size // 7) if style["outlined"] else 0 if item["kind"] == "text_bubble" else max(1, size // 12)


def _pronto(img, item, linhas, f, style, font_name, max_size, texto, forma, quadro=None, cabe=True):
    """Aplica deslocamento e giro, desenha e devolve o que foi feito (vai para o relatório, a tela e o PSD)."""
    dx, dy = forma.get("desl") or (0, 0); giro = forma.get("giro") or 0
    linhas = [(t, x + dx, y + dy) for t, x, y in linhas]; cont = _contorno(style, item, f.tam)
    box = [10 ** 9, 10 ** 9, -10 ** 9, -10 ** 9]
    for t, x, y in linhas:
        bb = f.caixa(t, x, y, cont); box = [min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3])]
    moldura = [quadro[0] + dx, quadro[1] + dy, quadro[2] + dx, quadro[3] + dy] if quadro else list(box)
    centro = ((moldura[0] + moldura[2]) / 2, (moldura[1] + moldura[3]) / 2)
    _riscar(img, f, linhas, style["fill"], cont, style["stroke"], giro, centro)
    if giro:       # o texto gira em torno do centro da moldura, que pode não ser o dele
        a = math.radians(giro); mx, my = (box[0] + box[2]) / 2 - centro[0], (box[1] + box[3]) / 2 - centro[1]
        g = girada(box, giro); vx = mx * math.cos(a) - my * math.sin(a) - mx; vy = mx * math.sin(a) + my * math.cos(a) - my
        box = [math.floor(g[0] + vx), math.floor(g[1] + vy), math.ceil(g[2] + vx), math.ceil(g[3] + vy)]
    return {"fit": cabe, "used": texto, "size": f.tam, "max_size": max_size, "font": font_name, "rect": box, "moldura": moldura,
            "linhas": [[t, round(x, 2), y] for t, x, y in linhas], "contorno": cont, "cor": style["fill"], "cor_contorno": style["stroke"], "giro": giro}


def altura_da_letra(original, item):
    """Altura (px) das maiúsculas do balão, medida na tinta da página original. None se não der para medir com segurança.
    A caixa do leitor tem folga que muda de balão para balão: por ela, a letra saía ora menor, ora maior que a original."""
    if item["kind"] != "text_bubble" or not _latin_segs(item) or not is_caps(item.get("ocr") or ""):
        return None
    x0, y0, x1, y1 = item["box"]; g = np.asarray(original.crop((max(0, x0), max(0, y0), x1, y1)).convert("L"))
    if min(g.shape) < 8:
        return None
    if np.median(g) < 110:                      # letra clara em balão escuro
        g = 255 - g
    _, m = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU); _, _, st, _ = cv2.connectedComponentsWithStats(m, 8)
    hs = np.array([h for x, y, w, h, a in st[1:] if h >= 7 and .12 * h <= w <= 2.2 * h and a > .15 * w * h
                   and x > 0 and y > 0 and x + w < m.shape[1] and y + h < m.shape[0]], float)      # encostou na borda: contorno
    if len(hs) < 3:
        return None
    return float(np.median(hs[hs >= .72 * np.percentile(hs, 85)]))


def typeset(img: Image.Image, item, text_full, text_short, font_name, style, caps=True, allow_vertical=True, vizinhos=(), forma=None, letra=None):
    """Escreve a tradução no lugar do texto original. forma = ajustes feitos à mão no editor:
    quadro (retângulo do texto), desl (deslocamento), giro (graus), tamanho (px). Sem eles, tudo é automático.
    letra = altura da letra original, quando deu para medir (altura_da_letra)."""
    font_path = str(FONTS / font_name); forma = forma or {}; tam, quadro = forma.get("tamanho"), forma.get("quadro")
    if quadro:
        ts = [t.upper() if caps else t for t in ([text_full] + ([text_short] if text_short and text_short != text_full else []))]
        t, size, hifen = (ts[0], tam, not _no_quadro(ts[0], font_path, quadro, tam)) if tam else _maior_no_quadro(ts, font_path, quadro)
        linhas, cabe = _no_quadro(t, font_path, quadro, size, sobra=True, hifen=hifen)
        return _pronto(img, item, linhas, Fonte(font_path, size), style, font_name, size, t, forma, quadro, cabe)
    mask, cx = area_mask(img, item, vizinhos)
    bw, bh = item["box"][2] - item["box"][0], item["box"][3] - item["box"][1]
    one_word = len(text_full.split()) == 1 and len(text_full) <= 8
    vertical = allow_vertical and bh > 1.8 * bw and one_word
    caps_est = []
    for sg in ([] if vertical else _latin_segs(item)):
        w, h = sg["box"][2] - sg["box"][0], sg["box"][3] - sg["box"][1]
        n = max(1, len(sg["text"].replace(" ", "")))
        caps_est.append(min(0.78 * h, 1.5 * w / n))   # caixa inclinada infla a altura; a largura por letra não
    if vertical:   # SFX empilhado: uma letra por linha, como no original
        n = max(1, len(re.sub(r"[^A-Za-zÀ-ÿ]", "", text_full)))
        caps_est = [min(0.8 * bw, 0.85 * bh / n)]
    if caps_est:
        orig_cap = float(np.median(caps_est))
        if letra and not vertical and .6 <= letra / orig_cap <= 1.6:        # muito longe da estimativa: mediu outra coisa
            orig_cap = letra
    elif asiaticos(item.get("ocr")):
        # japonês: tamanho do ideograma ~ raiz(área / nº de caracteres); letra latina ~60% dele
        orig_cap = 0.6 * (bw * bh / asiaticos(item["ocr"])) ** 0.5
    else:
        orig_cap = (item["box"][3] - item["box"][1]) * 0.5
    max_size = max(MIN_SIZE, round(orig_cap / cap_ratio(font_path))); leg = encaixe.legivel(img.width)
    cx0, cy0 = (item["box"][0] + item["box"][2]) // 2, (item["box"][1] + item["box"][3]) / 2
    # outro texto no mesmo balão: cada um fica no seu lugar. Sozinho, o texto vai para o centro do balão.
    b = item.get("bubble") or item["box"]; junto = item["kind"] != "text_bubble" or any(_overlap(v, b) for v in vizinhos)
    dentro = lambda mask, cx: encaixe.Area(mask, cx0 if junto and mask[int(min(max(cy0, 0), mask.shape[0] - 1)), min(max(cx0, 0), mask.shape[1] - 1)] else cx, cy0 if junto else None, junto)
    area = dentro(mask, cx)
    # japonês: o OCR lê o bloco inteiro (sem linhas), então não há nº de linhas original a respeitar
    orig_lines = 99 if vertical or item["kind"] == "text_bubble" or asiaticos(item.get("ocr")) else _orig_lines(item)
    juntos = _tres_pontos(font_path) and re.search(r"\w", text_full)
    alta = lambda x: (lambda t: re.sub(r"(?<!\.)\.{3}(?!\.)", "…", t) if juntos else t)(x.upper() if caps else x); abrir = lambda s: Fonte(font_path, s); cheia = alta(text_full); r = None
    if vertical:
        # pontuação final fica junto da última letra ("H!")
        m = re.match(r"^(.*?)([!?.…]*)$", cheia, re.S); letras = list(m.group(1)) or [cheia]; letras[-1] += m.group(2)
        r = encaixe.encaixar([("\n".join(letras), 0, ["exato"])], abrir, area, max_size, max(MIN_SIZE, int(.5 * max_size)), leg, entrelinha=.95)
        r = r and (cheia, *r[1:])
    else:
        if "\n" in text_full.strip():      # a pessoa escolheu as quebras: só muda se a letra ficasse pequena demais
            r = encaixe.encaixar([(cheia, 0, ["exato"])], abrir, area, tam or max_size, tam or max(MIN_SIZE, int(max_size * .5)), leg)
        if not r:
            curta = [(alta(text_short), encaixe.CURTA, ["", "hifen"])] if text_short and text_short != text_full and not tam else []
            opcoes = [(cheia, 0, ["", "hifen"])] + curta
            r = encaixe.encaixar(opcoes, abrir, area, tam or max_size, tam or MIN_SIZE, leg, orig_lines)
            if r and not tam and item["kind"] == "text_bubble" and r[1] < .85 * max_size:      # balão apertado: chega mais perto da borda
                r2 = encaixe.encaixar(opcoes, abrir, dentro(*area_mask(img, item, vizinhos, .04)), max_size, r[1], leg, orig_lines)
                r = r2 if r2 and r2[1] > r[1] else r
    if r:
        usado = text_short if r[0] != cheia and r[0] == alta(text_short or "") else text_full      # com os pontos como foram escritos
        return _pronto(img, item, r[2], abrir(r[1]), style, font_name, max_size, usado.upper() if caps else usado, forma)
    if vertical:   # empilhado não coube: tenta na horizontal
        return typeset(img, item, text_full, text_short, font_name, style, caps, allow_vertical=False, vizinhos=vizinhos, forma=forma, letra=letra)
    # não coube de jeito nenhum (ou o tamanho foi escolhido à mão): escreve passando do balão, marcado como "não coube".
    # Balão vazio esconderia a fala de quem revisa.
    t = text_full.upper() if caps else text_full; q = item.get("bubble") or item["box"]; size = tam or max(MIN_SIZE, min(int(.7 * max_size), leg))
    linhas, _ = _no_quadro(t, font_path, q, size, sobra=True, hifen=True)
    return _pronto(img, item, linhas, Fonte(font_path, size), style, font_name, max_size, t, forma, cabe=False)


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def typeset_note(img: Image.Image, item, text, font_name="Anton-Regular.ttf", avoid=()):
    """Legenda de SFX japonês: a arte original fica intacta e a tradução vai pequena ao lado,
    como nas edições BR. Tenta embaixo, em cima, à esquerda e à direita da onomatopeia."""
    W, H = img.size
    x0, y0, x1, y1 = item["box"]; bw = x1 - x0
    size = int(min(max(18, 0.32 * min(bw, y1 - y0)), 40))
    t = " ".join(text.upper().split())
    while size >= 14:
        f = Fonte(FONTS / font_name, size)
        tw = f.largura(t); bb = f.caixa(t); th = bb[3] - bb[1]
        cx = (x0 + x1) / 2
        for x, y in ((cx - tw / 2, y1 + 4), (cx - tw / 2, y0 - th - 8), (x0 - tw - 6, (y0 + y1) / 2 - th / 2),
                     (x1 + 6, (y0 + y1) / 2 - th / 2)):
            r0 = [x - 4, y - 4, x + tw + 4, y + th + bb[1] + 4]
            if x >= 2 and y >= 2 and x + tw <= W - 2 and y + th + bb[1] <= H - 2 and not any(_overlap(r0, a) for a in avoid):
                sw = max(2, size // 8)
                f.desenhar(img, x, y, t, "black", sw, "white")
                r = f.caixa(t, x, y, sw)
                return {"fit": True, "used": t, "size": size, "max_size": size, "font": font_name, "rect": r, "moldura": list(r),
                        "linhas": [[t, round(x, 2), round(y, 2)]], "contorno": sw, "cor": "black", "cor_contorno": "white"}
        size -= 2
    if avoid:      # não achou lugar livre: aceita sobrepor a arte (melhor que não traduzir)
        return typeset_note(img, item, text, font_name)
    return {"fit": False, "used": t, "font": font_name}


def over_art(img: Image.Image, item, pad=12):
    """Texto livre sobre desenho (fundo em volta não é liso e claro)? Nesse caso a tradução vai
    numa legenda discreta e a arte original fica intacta (MANGA_TEXTO_ARTE=discreto)."""
    g = np.array(img.convert("L")); H, W = g.shape
    if item.get("em_pe"):            # frase na lateral: a moldura do quadro passa rente, então vale o fundo de dentro da caixa
        x0, y0, x1, y1 = item["box"]; d = g[max(0, y0):y1, max(0, x0):x1]
        if d.size and (d > 225).mean() > .5 and ((d > 90) & (d < 200)).mean() < .2:
            return False
    regs = clean_regions(item)
    x0 = max(0, min(r[0] for r in regs) - pad); y0 = max(0, min(r[1] for r in regs) - pad)
    x1 = min(W, max(r[2] for r in regs) + pad); y1 = min(H, max(r[3] for r in regs) + pad)
    ring = np.ones((y1 - y0, x1 - x0), bool)
    ring[pad:-pad or None, pad:-pad or None] = False
    bg = g[y0:y1, x0:x1][ring]
    if len(bg) and bg.std() < 12 and np.median(bg) > 200:
        return False
    f = fundo.analisar(np.asarray(img), item["box"], folga=pad)      # fundo liso de outra cor também não é desenho
    return not (f is not None and f.liso and fundo.apagavel(f, item["box"]))


def caixinha(draw, r, size):
    """Fundo branco da legenda discreta."""
    draw.rounded_rectangle(r, radius=max(4, size // 3), fill=(255, 255, 255, 235), outline=(0, 0, 0, 255), width=2)


def typeset_caption(img: Image.Image, item, text, font_name, avoid=(), caps=True, forma=None):
    """Tradução discreta de texto sobre a arte: caixinha branca com letra pequena, ao lado do
    original (embaixo, em cima, à esquerda, à direita) ou, se não houver espaço, no canto dele.
    O desenho não é apagado nem borrado. forma: quadro e tamanho escolhidos no editor."""
    W, H = img.size; draw = ImageDraw.Draw(img, "RGBA")
    t = text.upper() if caps else text; forma = forma or {}

    def escrever(r, f, lines, size, cabe=True):
        pad = max(5, size // 3); lh = int(size * 1.18); larg = r[2] - r[0]
        caixinha(draw, r, size)
        pos = [(l, r[0] + (larg - f.largura(l)) / 2, r[1] + pad + k * lh) for k, l in enumerate(lines)]
        for l, x, y in pos:
            f.desenhar(img, x, y, l, "black")
        return {"fit": cabe, "used": t, "size": size, "max_size": size, "font": font_name, "rect": list(r), "moldura": list(r),
                "linhas": [[l, round(x, 2), y] for l, x, y in pos], "contorno": 0, "cor": "black", "cor_contorno": "white", "caixa": True}

    def cabe_em(q, size):
        f = Fonte(FONTS / font_name, size); pad = max(5, size // 3); lines = quebra.quebrar(t, f, q[2] - q[0] - 2 * pad, size < 14)
        ok = max(map(f.largura, lines), default=0) <= q[2] - q[0] - 2 * pad and int(size * 1.18) * len(lines) + 2 * pad <= q[3] - q[1]
        return f, lines, ok
    q = forma.get("quadro")
    if q:
        size = forma.get("tamanho") or next((k for k in range(60, 8, -1) if cabe_em(q, k)[2]), 8)
        return escrever(q, *cabe_em(q, size)[:2], size, cabe_em(q, size)[2])
    x0, y0, x1, y1 = item["box"]; bw = x1 - x0
    maxw = int(min(max(bw, 0.24 * W), 0.42 * W))
    size = forma.get("tamanho") or int(min(max(18, 0.02 * W), 34)); menor = min(size, 12)
    while size >= menor:
        f = Fonte(FONTS / font_name, size); pad = max(5, size // 3); lh = int(size * 1.18)
        lines = quebra.quebrar(t, f, maxw - 2 * pad)
        bwid = int(max(f.largura(l) for l in lines)) + 2 * pad; bhei = lh * len(lines) + 2 * pad
        cx = (x0 + x1) / 2
        cands = [(cx - bwid / 2, y1 + 6), (cx - bwid / 2, y0 - bhei - 6), (x0 - bwid - 6, y0), (x1 + 6, y0),
                 (x0 + 4, y0 + 4), (x1 - bwid - 4, y0 + 4)]
        for bx, by in cands:
            bx, by = int(bx), int(by); r = [bx, by, bx + bwid, by + bhei]
            if bx >= 2 and by >= 2 and r[2] <= W - 2 and r[3] <= H - 2 and not any(_overlap(r, a) for a in avoid):
                return escrever(r, f, lines, size)
        size -= 2
    if avoid:      # sem lugar livre: aceita encostar em outro texto
        return typeset_caption(img, item, text, font_name, (), caps, forma)
    return {"fit": False, "used": t, "font": font_name}


def _latin_segs(item):
    return [s for s in item.get("segments", []) if len(re.sub(r"[^A-Za-z]", "", s["text"])) >= 2]


def _orig_lines(item):
    """Quantas linhas o texto original tinha (segmentos do OCR agrupados por altura)."""
    segs = sorted(_latin_segs(item), key=lambda s: (s["box"][1] + s["box"][3]) / 2)
    rows, last = 0, None
    for s in segs:
        c = (s["box"][1] + s["box"][3]) / 2; h = s["box"][3] - s["box"][1]
        if last is None or abs(c - last) > 0.5 * h:
            rows += 1; last = c
    return max(1, rows)


def is_caps(ocr_text):
    letters = re.sub(r"[^A-Za-z]", "", ocr_text)
    return not letters or sum(c.isupper() for c in letters) / len(letters) >= 0.5
