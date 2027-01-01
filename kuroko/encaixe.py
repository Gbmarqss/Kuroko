"""Encaixe do texto na forma do balão: tamanho da letra, número de linhas e onde quebrar são escolhidos juntos.

Cada saída possível tem um custo: letra menor, palavra separada, versão curta, artigo pendurado, palavrinha sozinha, linhas
desiguais. Vence a de menor custo, e não a primeira que couber. Todas as linhas ficam no mesmo eixo, como faz um letrista.
"""
import math, re

import cv2
import numpy as np

from . import quebra

CURTA, LINHAS_A_MAIS = .30, .35
MIUDA = re.compile(r"[\W\d_]")


def legivel(largura_pagina):
    """Tamanho de letra (px) que ainda se lê bem numa página desta largura."""
    return min(24, max(11, round(.013 * largura_pagina)))


def custo_tamanho(s, hi, leg):
    """Diminuir pesa pouco enquanto a letra ainda é grande na página, e muito quando fica difícil de ler."""
    ref = min(hi, 2.2 * leg); c = .35 * math.log(hi / max(s, ref)) + math.log(ref / min(s, ref))
    return c + (4 * math.log(leg / s) if s < min(leg, hi) else 0)


class Area:
    """A área útil vista a partir de um eixo vertical: quanto cabe para cada lado em cada altura."""

    def __init__(self, mask, cx, cy=None, preso=False):
        ys, xs = np.nonzero(mask); self.ok = len(ys) > 0
        if not self.ok:
            return
        self.topo, self.fim = int(ys.min()), int(ys.max()) + 1; x0, x1 = int(xs.min()), int(xs.max()) + 1; sub = mask[self.topo:self.fim, x0:x1] > 0
        larg = x1 - x0; eixos = [cx] if preso else sorted({cx, *np.linspace(max(x0, cx - .22 * larg), min(x1 - 1, cx + .22 * larg), 9).round().astype(int).tolist()})
        best = None
        for ax in eixos:
            meia = self._meia(sub, int(ax) - x0); v = float((meia.astype(float) ** 1.5).sum()) * (1 - .15 * abs(ax - cx) / max(1, larg))
            if best is None or v > best[0] * 1.01:
                best = (v, int(ax), meia)
        _, self.eixo, self.meia = best; p = self.meia.astype(float) ** 2
        centro = self.topo + float((np.arange(len(p)) * p).sum() / p.sum()) if p.sum() else (self.topo + self.fim) / 2
        self.cy = cy if cy is not None else centro

    @staticmethod
    def _meia(sub, c):
        h, w = sub.shape
        if not 0 <= c < w:
            return np.zeros(h, np.int32)
        e = np.argmin(np.pad(sub[:, :c + 1][:, ::-1], ((0, 0), (0, 1))), axis=1); d = np.argmin(np.pad(sub[:, c:], ((0, 0), (0, 1))), axis=1)
        return np.maximum(0, np.minimum(e, d)).astype(np.int32)


def _faixas(area, alto):
    """Meia largura livre comum a uma linha de texto com esta altura, para cada altura inicial."""
    a = max(1, alto); m = area.meia.astype(np.float32).reshape(-1, 1)
    if a >= len(m):
        return np.zeros(1, np.float32)
    return cv2.erode(m, np.ones((a, 1), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT, borderValue=0).ravel()[:len(m) - a + 1]


def _forma(ped, linhas, font, larg, fins):
    """Custo do desenho das linhas: hífens, palavras penduradas ou sozinhas, linhas muito desiguais."""
    c = 0.0; n = len(linhas); ws = [font.largura(l) for l in linhas]
    for k, (l, (sep, prox)) in enumerate(zip(linhas, fins)):
        c += quebra.custo_fim(l, sep, k == n - 1, prox)
        if n > 1 and len(MIUDA.sub("", l)) <= 2 and sep != "\n":
            c += .14
    if n > 1:
        m = max(ws); c += .22 * sum((1 - w / m) ** 2 for w in ws[:-1]) / (n - 1) + .06 * (1 - ws[-1] / m)
        meio = max(ws[1:-1], default=0)
        c += .045 * max(0, n - 6)                           # coluna comprida: melhor um ponto a menos e linhas mais cheias
        if n > 2 and meio < .8 * min(ws[0], ws[-1]):        # cintura fina: lê mal num balão redondo
            c += .08
    return c


def _num(area, ped, font, s, lh, max_lines, tinta):
    """A melhor divisão neste tamanho: (custo, [(texto, x, y)]) ou None. tinta = (topo, altura) da letra dentro da linha."""
    dt, alto = tinta; faixa = _faixas(area, alto); maior = 2 * float(faixa.max())
    obrig = sum(x == "\n" for _, x in ped); palavra = max(font.largura(t + ("-" if x == "-" else "")) for t, x in ped)
    if palavra > maior:
        return None
    total = sum(font.largura(t + " ") for t, _ in ped); n0 = max(1, obrig, math.ceil(.8 * total / max(1.0, maior))); best, achou = None, 0
    for n in range(n0, min(len(ped), max_lines) + 1):
        bloco = (n - 1) * lh + alto
        if bloco > len(area.meia):
            break
        livre = (len(area.meia) - bloco) / 2; passos = (0.0,) + tuple(x for d in (.06, .12, .2) for x in (-d * len(area.meia), d * len(area.meia)))
        aqui = None
        for d in passos:
            y = area.cy - area.topo - bloco / 2 + d
            if d and abs(d) > livre + 1:
                continue
            y = int(round(min(max(0, y), len(area.meia) - bloco))); larg = [2 * float(faixa[min(len(faixa) - 1, y + k * lh)]) for k in range(n)]
            r = quebra.equilibrar(ped, font, larg, com_fins=True)
            if not r:
                continue
            c = _forma(ped, r[0], font, larg, r[1]) + .9 * abs(d) / len(area.meia)
            if aqui is None or c < aqui[0]:
                aqui = (c, [(t, area.eixo - font.largura(t) / 2, area.topo + y + k * lh - dt) for k, t in enumerate(r[0])])
        if aqui:
            achou += 1
            if best is None or aqui[0] < best[0]:
                best = aqui
        if achou == 3:
            break
    return best


def encaixar(textos, fonte, area, hi, lo, leg, max_linhas=99, entrelinha=1.12):
    """textos = [(texto, custo extra, [modos])], modos "", "hifen" ou "exato". fonte(tamanho) abre a letra.
    Devolve (texto, tamanho, [(linha, x, y)]) ou None se nada coube entre hi e lo."""
    if not area.ok:
        return None
    best = None
    for texto, extra, modos in textos:
        for modo in modos:
            ped = quebra.pedacos(texto, modo == "hifen", modo == "exato")
            if not ped:
                continue
            for linhas, mais in ((max_linhas, 0), (99, LINHAS_A_MAIS)) if max_linhas < 99 else ((99, 0),):
                s = hi
                while s >= lo:
                    base = custo_tamanho(s, hi, leg) + extra + mais
                    if best and base >= best[0]:
                        break
                    f = fonte(s); t0 = f.caixa("H"); r = _num(area, ped, f, s, max(1, int(s * entrelinha)), linhas, (t0[1], max(1, math.ceil((t0[3] - t0[1]) * 1.06))))
                    if r and (best is None or base + r[0] < best[0]):
                        best = (base + r[0], texto, s, r[1])
                    s -= 1 if s < 40 else 2
    return best[1:] if best else None
