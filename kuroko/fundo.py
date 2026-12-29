"""Fundo liso de qualquer cor (balão preto, colorido ou com degradê), comum em webtoon.

O fundo em volta do texto é aproximado por uma superfície suave de cor. O que se afasta dela é letra ou contorno.
Serve para apagar o texto sem mancha, saber a cor original da letra e achar até onde vai o interior do balão.
"""
from dataclasses import dataclass

import cv2
import numpy as np

LONGE = 14          # distância de cor a partir da qual o pixel não é mais fundo


@dataclass
class Fundo:
    x0: int
    y0: int
    cor: np.ndarray       # superfície (h, w, 3) da região analisada
    longe: np.ndarray     # distância de cada pixel à superfície
    suave: bool           # existe um fundo uniforme ou em degradê atrás do texto
    liso: bool            # suave, e a borda da caixa inteira também (não há desenho em volta do texto)
    colorido: bool

    @property
    def claro(self):
        return float(np.median(self.cor.mean(axis=2))) > 200


def _base(h, w):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); x = x / max(1, w - 1) - .5; y = y / max(1, h - 1) - .5
    return np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], axis=2)


def analisar(arr, box, folga=6):
    """arr: página RGB; box: caixa do texto."""
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = max(0, box[0] - folga), max(0, box[1] - folga), min(W, box[2] + folga), min(H, box[3] + folga)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    reg = arr[y0:y1, x0:x1].astype(np.float32); h, w = reg.shape[:2]
    b = max(3, folga // 2 + 1); aro = np.ones((h, w), bool); aro[b:-b, b:-b] = False
    # cor mais comum na borda da caixa (o contorno do balão pode passar por ali)
    q = (reg[aro] // 24).astype(int); _, inv, n = np.unique(q, axis=0, return_inverse=True, return_counts=True)
    inicio = np.median(reg[aro][inv.ravel() == n.argmax()], axis=0)
    longe = np.abs(reg - inicio).max(axis=2); B = _base(h, w); sup = np.broadcast_to(inicio, reg.shape).astype(np.float32)
    for termos, lim in ((3, 45), (3, 28), (6, 20), (6, LONGE)):
        v = np.flatnonzero(longe < lim)
        if len(v) < 40:
            break
        v = v[::max(1, len(v) // 5000)]
        coef, *_ = np.linalg.lstsq(B.reshape(-1, 6)[v, :termos], reg.reshape(-1, 3)[v], rcond=None)
        sup = np.clip(B[:, :, :termos] @ coef, 0, 255); longe = np.abs(reg - sup).max(axis=2)
    perto = longe < LONGE
    suave = perto.mean() > 0.35 and float(longe[perto].mean()) < 5
    colorido = float((reg.max(axis=2) - reg.min(axis=2) > 30).mean()) > 0.004      # basta um canto da caixa sobre o céu
    return Fundo(x0, y0, sup, longe, bool(suave), bool(suave and perto[aro].mean() > 0.8), colorido)


def mascara_letras(f: Fundo, box, folga=4):
    """Letras e contornos dentro da caixa. Traço que sai dela (contorno do balão, desenho) fica."""
    h, w = f.longe.shape
    bx = [max(0, box[0] - folga - f.x0), max(0, box[1] - folga - f.y0), min(w, box[2] + folga - f.x0), min(h, box[3] + folga - f.y0)]
    ink = (f.longe > 10).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    dentro = np.zeros(n, bool)
    for k in range(1, n):
        x, y, cw, ch = st[k, :4]
        toca = x <= 0 or y <= 0 or x + cw >= w or y + ch >= h
        dentro[k] = not toca and x >= bx[0] and y >= bx[1] and x + cw <= bx[2] and y + ch <= bx[3]
    m = cv2.dilate(dentro[lab].astype(np.uint8), np.ones((5, 5), np.uint8))
    fora = (~dentro); fora[0] = False
    m[fora[lab]] = 0
    return m > 0


def miolo(f: Fundo, box, folga=4):
    """Tudo que não é fundo dentro do balão: buracos da mancha de fundo que mais ocupa a caixa.
    Fora da mancha (contorno, céu atrás do balão) nada é tocado."""
    h, w = f.longe.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats((f.longe < LONGE).astype(np.uint8), 4)
    if n < 2:
        return np.zeros((h, w), bool)
    c, _ = cv2.findContours((lab == 1 + int(st[1:, 4].argmax())).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    dentro = np.zeros((h, w), np.uint8); cv2.drawContours(dentro, c, -1, 1, -1)
    cx = np.zeros((h, w), np.uint8)
    cx[max(0, box[1] - folga - f.y0):box[3] + folga - f.y0, max(0, box[0] - folga - f.x0):box[2] + folga - f.x0] = 1
    letra = cv2.dilate((f.longe > 10).astype(np.uint8) & dentro & cx, np.ones((5, 5), np.uint8))
    return (letra & dentro) > 0


def apagavel(f: Fundo, box):
    """As letras se soltam do desenho? Se boa parte da tinta está ligada a algo fora da caixa, apagar deixaria sobra."""
    m = mascara_letras(f, box); h, w = m.shape
    c = np.s_[max(0, box[1] - f.y0):min(h, box[3] - f.y0), max(0, box[0] - f.x0):min(w, box[2] - f.x0)]
    tinta = f.longe[c] > 45
    return tinta.sum() == 0 or (tinta & ~m[c]).sum() < 0.1 * tinta.sum()


def apagar(arr, f: Fundo, box, balao=False):
    """Troca as letras pela superfície do fundo. Altera arr no lugar."""
    m = mascara_letras(f, box); h, w = m.shape
    if balao:
        m |= miolo(f, box)
    reg = arr[f.y0:f.y0 + h, f.x0:f.x0 + w]; reg[m] = np.round(f.cor[m]).astype(np.uint8)
    return m


def degrade(f: Fundo):
    """Diferença entre a parte mais clara e a mais escura do fundo ajustado."""
    return float((np.percentile(f.cor, 97, axis=(0, 1)) - np.percentile(f.cor, 3, axis=(0, 1))).max())


def _hex(c):
    r, g, b = (int(v) for v in c); lum = .3 * r + .59 * g + .11 * b
    if max(r, g, b) - min(r, g, b) < 40:
        if lum < 70:
            return "black"
        if lum > 205:
            return "white"
    return f"#{r:02x}{g:02x}{b:02x}"


def estilo(arr, box, balao=False):
    """Cor da letra e do contorno quando o fundo é liso e a letra ou o fundo têm cor. None no caso comum
    (preto no branco), que segue a regra antiga."""
    f = analisar(arr, box)
    if f is None or not f.liso or (f.claro and not f.colorido):
        return None
    m = f.longe > 45
    if balao:
        m &= mascara_letras(f, box)     # o céu nos cantos da caixa, em volta do balão, não é letra
    if m.sum() < 30:
        return None
    h, w = m.shape; reg = arr[f.y0:f.y0 + h, f.x0:f.x0 + w]
    nucleo = cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0      # sem a borda misturada com o fundo
    px = reg[nucleo if nucleo.sum() >= 30 else m].astype(np.float32)
    _, rot, cen = cv2.kmeans(px, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0), 2, cv2.KMEANS_PP_CENTERS) \
        if len(px) > 2 else (0, np.zeros((len(px), 1), int), px[:1].repeat(2, 0))
    fundo = np.median(f.cor.reshape(-1, 3), axis=0)
    if np.abs(cen[0] - cen[1]).max() < 90 or min((rot == 0).mean(), (rot == 1).mean()) < 0.2:
        c = np.median(px, axis=0)
        if f.claro and _hex(c) == "black":
            return None
        return {"fill": _hex(c), "stroke": _hex(255 - fundo if np.abs(c - fundo).max() < 60 else fundo), "outlined": False}
    # duas cores: a de dentro é a letra, a que encosta no fundo é o contorno
    d = np.abs(reg[:, :, None].astype(np.float32) - cen[None, None]).max(axis=3).argmin(axis=2)
    borda = cv2.dilate((~m).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & m
    cont = int(np.mean(d[borda]) > 0.5) if borda.any() else 1
    return {"fill": _hex(cen[1 - cont]), "stroke": _hex(cen[cont]), "outlined": True}


def interior(arr, centro, limite, tol=5):
    """Área ligada ao centro com mudança suave de cor, dentro da caixa do balão. Máscara no tamanho do limite."""
    x0, y0, x1, y1 = limite; reg = cv2.GaussianBlur(arr[y0:y1, x0:x1], (3, 3), 0)
    h, w = reg.shape[:2]; m = np.zeros((h + 2, w + 2), np.uint8)
    s = (min(max(centro[0] - x0, 0), w - 1), min(max(centro[1] - y0, 0), h - 1))
    cv2.floodFill(reg.copy(), m, s, 0, (tol,) * 3, (tol,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (1 << 8))
    return m[1:-1, 1:-1]
