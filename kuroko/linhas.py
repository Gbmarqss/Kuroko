"""Leitura de balão linha por linha.

O RapidOCR procura as linhas sozinho e perde as curtas ("LET'S" em cima, "AT" no meio, o "I" isolado): a fala chega
quebrada à IA, que traduz errado com toda a certeza. Aqui as linhas saem da tinta do desenho, então nenhuma some, e o
modelo só reconhece o texto de cada uma. Também é bem mais rápido: uma passada, sem procurar."""
import cv2
import numpy as np

BAIXA = 0.5          # abaixo disto a linha é pontinho, risco ou pedaço de balão
SO_I = {"1", "I", "i", "l", "|"}


def _tinta(g):
    """Máscara das letras: o que difere do fundo, seja letra preta no branco ou branca no preto."""
    corte, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU); escura = g <= corte
    return escura if escura.mean() < .5 else ~escura


def _separar(fs, m, letra):
    """Acento e cedilha encostam na linha vizinha e juntam duas ou mais: separa onde há menos tinta, no passo da letra."""
    tinta = (m > 0).sum(1); out = []
    for a, b in fs:
        n = round((b - a) / (1.35 * letra)) if b - a > 1.9 * letra else 1; passo = (b - a) / n; cortes = [a]
        for k in range(1, n):
            c = a + k * passo; i, j = max(cortes[-1] + 2, int(c - .35 * letra)), min(b - 2, int(c + .35 * letra) + 1)
            if j > i:
                v = tinta[i:j]; cortes.append(i + int(np.argmax(v <= v.min() + .15 * (v.max() - v.min()))))     # o primeiro lugar vazio: o acento fica com a linha dele
        out += [[x, y] for x, y in zip(cortes, cortes[1:] + [b])]
    return out


def faixas(g):
    """([[y0, y1]], máscara limpa) das linhas de texto do recorte em cinza."""
    H, W = g.shape
    if g.max() - g.min() < 40:
        return [], np.zeros((H, W), np.uint8)
    m = _tinta(g).astype(np.uint8); n, rot, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8); fora = np.zeros(n, bool)
    for i in range(1, n):           # contorno do balão (chega à borda do recorte, que tem folga) e sujeira não são letra
        x, y, w, h, a = st[i]; borda = x == 0 or y == 0 or x + w == W or y + h == H
        fora[i] = a < 3 or borda or h > .8 * H and H > 60
    m[fora[rot]] = 0
    lin = np.r_[0, (m.sum(1) > 0).astype(int), 0]; d = np.diff(lin); fs = [list(map(int, f)) for f in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0])]
    if not fs:
        return [], m
    altas = np.array([st[i][3] for i in range(1, n) if not fora[i]]); letra = float(np.median(altas[altas >= .5 * np.percentile(altas, 90)]))
    fs = _separar(fs, m, letra); alts = [b - a for a, b in fs]; ref = float(np.median([a for a in alts if a >= .5 * max(alts)])); out = []
    for a, b in fs:                 # acento, til e ponto formam uma faixa baixa: pertencem à linha vizinha
        if out and min(b - a, out[-1][1] - out[-1][0]) < .45 * ref and a - out[-1][1] < .35 * ref:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [f for f in out if f[1] - f[0] >= 3], m


def recortes(crop):
    """[(caixa da linha no recorte, imagem pronta para o reconhecedor)]: só as letras, com folga, sobre fundo liso."""
    a = np.asarray(crop.convert("RGB")); fs, m = faixas(np.asarray(crop.convert("L"))); out = []
    for y0, y1 in fs:
        mm = m[y0:y1]; xs = np.nonzero(mm.sum(0))[0]; x0, x1 = int(xs[0]), int(xs[-1]) + 1; h = y1 - y0; p = max(2, int(h * .18))
        cor = a[y0:y1]; vazio = mm == 0; fundo = np.median(cor[vazio], axis=0).astype(np.uint8) if vazio.any() else np.full(3, 255, np.uint8)
        src = cor.copy(); src[cv2.dilate(mm, np.ones((3, 3), np.uint8)) == 0] = fundo
        im = np.empty((h + 2 * p, x1 - x0 + 4 * p, 3), np.uint8); im[:] = fundo
        q0, q1 = max(0, x0 - 2), min(a.shape[1], x1 + 2); k = 2 * p - (x0 - q0); im[p:p + h, k:k + q1 - q0] = src[:, q0:q1]
        f = 48 / im.shape[0]; out.append(([x0, y0, x1, y1], cv2.resize(im, (max(8, round(im.shape[1] * f)), 48), interpolation=cv2.INTER_CUBIC)))
    return out


def ler(crop, reconhecer, palavra=lambda t: False):
    """[(caixa, texto, confiança)] de cima para baixo. reconhecer: [imagem] -> [(texto, confiança)].
    palavra(texto): é palavra conhecida do idioma? Linha curta com nota baixa ("SO") só fica se for."""
    rs = recortes(crop)
    lidas = [(c, t.strip(), float(cf)) for (c, _), (t, cf) in zip(rs, reconhecer([im for _, im in rs]))] if rs else []
    boas = any(cf >= BAIXA and sum(x.isalpha() for x in t) >= 2 for _, t, cf in lidas); out = []
    for c, t, cf in lidas:
        if t in SO_I and boas and cf >= .25 and c[3] - c[1] > c[2] - c[0]:
            t, cf = "I", max(cf, BAIXA)             # o "I" sozinho na linha sai como "1" e com nota baixa
        elif boas and .3 <= cf < BAIXA and palavra(t):
            cf = BAIXA
        if cf >= BAIXA and (4 * sum(x.isalnum() for x in t) >= len(t) > 0 or 0 < len(t) <= 5):         # pontinhos sem fim são textura do desenho
            out.append((c, t, cf))
    return out
