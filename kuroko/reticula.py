"""Balão com retícula (pontinhos, listras, granulado), comum em lembrança e pensamento.

O interior não é branco nem liso: um limiar de cor o picota, e um preenchimento liso deixa mancha. Aqui a retícula é
dissolvida com desfoque só para achar o contorno do balão, e o que estava atrás das letras é refeito copiando pedaços do
próprio balão, na posição em que o desenho da retícula continua sem emenda.
"""
from dataclasses import dataclass

import cv2
import numpy as np

DESFOQUES = (1.5, 2.2, 3.2, 4.5)
LADO, ABA = 20, 7          # pedaço copiado e a faixa em volta dele que precisa combinar


@dataclass
class Balao:
    x0: int
    y0: int
    dentro: np.ndarray     # 0/1, interior do balão (com as letras)
    borrado: np.ndarray
    tom: float             # cinza médio da retícula
    desfoque: float


def _cinza(arr):
    return arr if arr.ndim == 2 else cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)


def cheio(m):
    c, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); out = np.zeros_like(m); cv2.drawContours(out, c, -1, 1, -1)
    return out


def achar(arr, box, bubble):
    """O interior do balão em volta do texto, ou None se não houver um contorno fechado em volta dele."""
    H, W = arr.shape[:2]; b = bubble or [box[0] - 40, box[1] - 40, box[2] + 40, box[3] + 40]
    x0, y0, x1, y1 = max(0, min(b[0], box[0]) - 4), max(0, min(b[1], box[1]) - 4), min(W, max(b[2], box[2]) + 4), min(H, max(b[3], box[3]) + 4)
    g = _cinza(arr[y0:y1, x0:x1]); h, w = g.shape
    if h < 12 or w < 12:
        return None
    tx = np.s_[max(0, box[1] - y0):max(1, box[3] - y0), max(0, box[0] - x0):max(1, box[2] - x0)]; melhor = None
    elipse = np.zeros((h, w), np.uint8); cv2.ellipse(elipse, (w // 2, h // 2), (max(1, w // 2 - 2), max(1, h // 2 - 2)), 0, 0, 360, 1, -1)
    for s in DESFOQUES:
        bl = cv2.GaussianBlur(g, (0, 0), s); tom = float(np.percentile(bl[tx], 70))
        if tom < 90:
            continue
        n, lab, st, _ = cv2.connectedComponentsWithStats((bl > tom * .72).astype(np.uint8), 4)
        if n < 2:
            continue
        ids = np.bincount(lab[tx].ravel(), minlength=n); ids[0] = 0; k = int(ids.argmax())
        if not ids[k]:
            continue
        m = cheio((lab == k).astype(np.uint8)); m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        fora = float((m & (1 - elipse)).sum()) / max(1, m.sum()); cobre = float(m[tx].mean()); area = float(m.sum()) / max(1, elipse.sum())
        nota = cobre + min(1.0, area) - 2 * max(0.0, fora - .12)
        if melhor is None or nota > melhor[0] + .03:
            melhor = (nota, Balao(x0, y0, m, bl, tom, s), cobre, area)
    if melhor is None or melhor[2] < .8 or melhor[3] < .35:
        return None
    return melhor[1]


def _letras(g, q, box, folga=5):
    """Máscara das letras (e do contorno claro delas) dentro do balão."""
    h, w = g.shape; cx = np.zeros((h, w), np.uint8)
    cx[max(0, box[1] - folga - q.y0):box[3] + folga - q.y0, max(0, box[0] - folga - q.x0):box[2] + folga - q.x0] = 1
    fino = cv2.GaussianBlur(g, (0, 0), max(1.0, q.desfoque * .6)); escuro = fino < q.tom * .62
    claro = fino > q.tom + .55 * (255 - q.tom) if q.tom < 225 else np.zeros_like(escuro)
    m = (escuro | claro).astype(np.uint8) & q.dentro & cx
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8); keep = np.zeros(n, bool); keep[1:] = st[1:, 4] >= 12
    m = cv2.morphologyEx(keep[lab].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    k = 2 * int(round(q.desfoque)) + 5
    return cv2.dilate(m, np.ones((k, k), np.uint8)) & cv2.erode(q.dentro, np.ones((3, 3), np.uint8))


def granulado(arr, q, box, lado=16):
    """O interior é mesmo retícula? Ela aparece por igual no balão todo; num balão branco só há letras e um ou outro risco."""
    h, w = q.dentro.shape; g = _cinza(arr[q.y0:q.y0 + h, q.x0:q.x0 + w]); m = cv2.erode(q.dentro, np.ones((7, 7), np.uint8))
    cx = np.zeros_like(m); cx[max(0, box[1] - 8 - q.y0):box[3] + 8 - q.y0, max(0, box[0] - 8 - q.x0):box[2] + 8 - q.x0] = 1
    longe = cv2.distanceTransform((g >= 225).astype(np.uint8), cv2.DIST_L2, 3)
    if not m.any() or float((longe[m > 0] > 7).mean()) > .06:      # há clarões sem ponto nenhum: é papel branco
        return False
    fora = m & (1 - cx)
    if fora.sum() < .15 * m.sum():             # o texto toma o balão quase todo: olha em volta das letras
        fora = m & (1 - _letras(g, q, box))
    tinta = (g < 225).astype(np.uint8) & fora; area, com = [], []
    for y in range(0, h - lado + 1, lado):
        for x in range(0, w - lado + 1, lado):
            a = int(fora[y:y + lado, x:x + lado].sum())
            if a >= .6 * lado * lado:
                area.append(a); com.append(int(tinta[y:y + lado, x:x + lado].sum()))
    return len(area) >= 4 and float(np.mean(np.array(com) > .03 * np.array(area))) >= .75


def refazer(arr, q, box):
    """Apaga as letras e continua a retícula por baixo. Altera arr no lugar. False se não há de onde copiar."""
    h, w = q.dentro.shape; reg = arr[q.y0:q.y0 + h, q.x0:q.x0 + w]; g = _cinza(reg); falta = _letras(g, q, box)
    if not falta.any():
        return True
    bom = cv2.erode(q.dentro, np.ones((5, 5), np.uint8)) & (1 - falta)
    if bom.sum() < 400:
        return False
    fonte = g.astype(np.float32); ruim = (1 - bom).astype(np.float32); novo = reg.copy(); fonte[bom == 0] = -600.0
    sabe = ((q.dentro > 0) & (falta == 0)).astype(np.uint8); pronto = g.astype(np.float32).copy()
    L = LADO
    while L >= 6:
        quer = [(y, x) for y in range(0, h, L) for x in range(0, w, L) if falta[y:y + L, x:x + L].any()]
        while quer:                       # primeiro os pedaços com mais vizinhos conhecidos: de fora para dentro
            quer.sort(key=lambda p: -float(sabe[max(0, p[0] - ABA):p[0] + L + ABA, max(0, p[1] - ABA):p[1] + L + ABA].mean()))
            y, x = quer.pop(0); ya, xa, yb, xb = max(0, y - ABA), max(0, x - ABA), min(h, y + L + ABA), min(w, x + L + ABA)
            f = falta[ya:yb, xa:xb]; viz = sabe[ya:yb, xa:xb].astype(np.float32); alvo = np.zeros_like(f); alvo[y - ya:y - ya + L, x - xa:x - xa + L] = f[y - ya:y - ya + L, x - xa:x - xa + L]
            if viz.sum() < 12:
                viz[:] = 1e-3
            custo = cv2.matchTemplate(fonte, pronto[ya:yb, xa:xb], cv2.TM_SQDIFF, mask=viz) / max(1e-3, float(viz.sum()))
            livre = cv2.matchTemplate(ruim, alvo.astype(np.float32), cv2.TM_CCORR)
            custo[livre > .5] = np.inf
            j = int(np.argmin(custo)); sy, sx = divmod(j, custo.shape[1])
            if not np.isfinite(custo[sy, sx]):
                continue
            c = alvo > 0; de = reg[sy:sy + f.shape[0], sx:sx + f.shape[1]]
            novo[ya:yb, xa:xb][c] = de[c]; pronto[ya:yb, xa:xb][c] = _cinza(de)[c]; sabe[ya:yb, xa:xb][c] = 1; falta[ya:yb, xa:xb][c] = 0
        if not falta.any():
            break
        L = L // 2
    if falta.any():
        novo[falta > 0] = int(round(q.tom))
    reg[:] = novo
    return True
