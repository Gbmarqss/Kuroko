"""Motor de texto: mede e desenha letras do mesmo jeito em Windows, Mac e Linux.

O Pillow só aplica ligaturas e kerning (GPOS) quando a biblioteca FriBiDi está instalada à parte, o que
não acontece no Windows. Aqui quem monta o texto é sempre o HarfBuzz (o mesmo do Chrome e do Firefox) e
quem desenha é o FreeType, os dois já embutidos nos pacotes `uharfbuzz` e `freetype-py`.

As larguras são lineares (unidades da fonte x tamanho, sem hinting): a quebra de linha não muda de um
sistema para outro nem entre a prévia do navegador e a página final.
"""
import ctypes, math
from functools import lru_cache
from pathlib import Path

import freetype as ft
import numpy as np
import uharfbuzz as hb
from PIL import Image, ImageColor

SUB = 4        # posições de subpixel por eixo x (1/4 de pixel)


class _Arquivo:
    """Uma fonte aberta. Lida em bytes: caminho com acento ou japonês não quebra no Windows."""

    def __init__(self, caminho):
        dados = Path(caminho).read_bytes()
        self.hb_face = hb.Face(hb.Blob(dados)); self.hb = hb.Font(self.hb_face)
        self.upem = self.hb_face.upem
        self.hb.scale = (self.upem, self.upem)
        self.ft = ft.Face.from_bytes(dados)
        self.asc = self.ft.ascender

    @lru_cache(8192)
    def formar(self, texto):
        """[(glifo, x, y)] e largura total, em unidades da fonte (kerning, ligaturas e alternativas aplicados)."""
        if not texto:
            return [], 0
        b = hb.Buffer(); b.add_str(texto); b.guess_segment_properties()
        hb.shape(self.hb, b)
        out, x = [], 0
        for i, p in zip(b.glyph_infos, b.glyph_positions):
            out.append((i.codepoint, x + p.x_offset, p.y_offset)); x += p.x_advance
        return out, x

    @lru_cache(4096)
    def tinta(self, glifo):
        """Caixa do desenho do glifo em unidades da fonte, y para cima. None = espaço."""
        e = self.hb.get_glyph_extents(glifo)
        if not e or not e.width or not e.height:
            return None
        return e.x_bearing, e.y_bearing + e.height, e.x_bearing + e.width, e.y_bearing

    @lru_cache(4096)
    def bitmap(self, glifo, tam, sub, contorno):
        """(máscara 0-255, esquerda, topo) do glifo; contorno em pixels engorda a letra por fora."""
        self.ft.set_char_size(int(round(tam * 64)))
        self.ft.load_glyph(glifo, ft.FT_LOAD_NO_HINTING | ft.FT_LOAD_NO_BITMAP)
        g = self.ft.glyph.get_glyph()
        if contorno:
            s = ft.Stroker()
            s.set(int(round(contorno * 64)), ft.FT_STROKER_LINECAP_ROUND, ft.FT_STROKER_LINEJOIN_ROUND, 0)
            g.stroke(s)
        bg = g.to_bitmap(ft.FT_RENDER_MODE_NORMAL, ft.Vector(int(sub * 64 // SUB), 0), True)
        bm = bg.bitmap; h, w, passo = bm.rows, bm.width, abs(bm.pitch)
        if not h or not w:
            return None
        cru = np.frombuffer(ctypes.string_at(bm._FT_Bitmap.buffer, h * passo), np.uint8).reshape(h, passo)
        return cru[:, :w].copy(), bg.left, bg.top


@lru_cache(64)
def _abrir(caminho):
    return _Arquivo(caminho)


def _cor(c):
    return ImageColor.getrgb(c)[:3] if isinstance(c, str) else tuple(c)[:3]


class Fonte:
    """Fonte num tamanho. As posições são do canto superior esquerdo da linha (topo do ascendente), como no Pillow."""

    def __init__(self, caminho, tam):
        self.arq, self.tam = _abrir(str(caminho)), tam
        self.k = tam / self.arq.upem
        self.subida = math.ceil(self.arq.asc * self.k)      # do topo da linha até a linha de base

    def largura(self, texto):
        return self.arq.formar(texto)[1] * self.k

    def altura(self, texto):
        """Altura exata do desenho (sem arredondar), do ponto mais baixo ao mais alto."""
        t = [(gy + c[1], gy + c[3]) for g, _, gy in self.arq.formar(texto)[0] if (c := self.arq.tinta(g))]
        return (max(b for _, b in t) - min(a for a, _ in t)) * self.k if t else 0.0

    def caixa(self, texto, x=0, y=0, contorno=0):
        """[x0, y0, x1, y1] do texto desenhado em (x, y)."""
        glifos, larg = self.arq.formar(texto)
        x0, x1, y0, y1 = 0.0, larg * self.k, None, None
        for g, gx, gy in glifos:
            t = self.arq.tinta(g)
            if t:
                x0 = min(x0, (gx + t[0]) * self.k); x1 = max(x1, (gx + t[2]) * self.k)
                a, b = self.subida - (gy + t[3]) * self.k, self.subida - (gy + t[1]) * self.k
                y0 = a if y0 is None else min(y0, a); y1 = b if y1 is None else max(y1, b)
        y0, y1 = (0, 0) if y0 is None else (y0, y1)
        return [math.floor(x + x0 - contorno), math.floor(y + y0 - contorno),
                math.ceil(x + x1 + contorno), math.ceil(y + y1 + contorno)]

    def _mascara(self, texto, x, y, contorno, W, H):
        """Cobertura (0-255) do texto e o canto dela na imagem; None se cair toda fora."""
        base = int(round(y)) + self.subida; pecas = []
        for g, gx, gy in self.arq.formar(texto)[0]:
            px = x + gx * self.k; ix = math.floor(px); sub = int((px - ix) * SUB)
            b = self.arq.bitmap(g, self.tam, sub, contorno)
            if b:
                m, esq, topo = b
                pecas.append((m, ix + esq, base - int(round(gy * self.k)) - topo))
        if not pecas:
            return None
        X0, Y0 = max(0, min(p[1] for p in pecas)), max(0, min(p[2] for p in pecas))
        X1, Y1 = min(W, max(p[1] + p[0].shape[1] for p in pecas)), min(H, max(p[2] + p[0].shape[0] for p in pecas))
        if X1 <= X0 or Y1 <= Y0:
            return None
        tela = np.zeros((Y1 - Y0, X1 - X0), np.uint8)
        for m, px, py in pecas:
            a, b = max(px, X0), max(py, Y0); c, d = min(px + m.shape[1], X1), min(py + m.shape[0], Y1)
            if c > a and d > b:
                alvo = tela[b - Y0:d - Y0, a - X0:c - X0]
                np.maximum(alvo, m[b - py:d - py, a - px:c - px], out=alvo)
        return tela, X0, Y0

    def desenhar(self, img: Image.Image, x, y, texto, cor="black", contorno=0, cor_contorno="white"):
        """Desenha em img (no lugar). Primeiro o contorno inteiro, depois as letras por cima."""
        for c, esp in (((cor_contorno, contorno),) if contorno else ()) + ((cor, 0),):
            m = self._mascara(texto, x, y, esp, *img.size)
            if m:
                tela, X0, Y0 = m
                img.paste(_cor(c), (X0, Y0), Image.fromarray(tela))

    def mascara(self, texto):
        """Letras em uint8 (0-255), recorte justo."""
        c = self.caixa(texto); im = Image.new("L", (max(1, c[2] - c[0]) + 8, max(1, c[3] - c[1]) + 8), 0)
        m = self._mascara(texto, 4 - c[0], 4 - c[1], 0, *im.size)
        return m[0] if m else np.zeros((1, 1), np.uint8)
