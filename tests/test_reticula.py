"""Balão de lembrança (pontinhos, listras, granulado): o texto usa o balão todo e a retícula continua por baixo."""
import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw
from kuroko import encaixe, quebra, render, reticula

EST = {"fill": "black", "stroke": "white", "outlined": True}; FONTE = "ComicNeue-Bold.ttf"


def _balao(tipo, W=420, H=420):
    y, x = np.mgrid[:H, :W]; a = np.full((H, W), 255, np.uint8)
    if tipo == "pontos":
        a[((x + y) % 8 < 3) & ((x - y) % 8 < 3)] = 0
    elif tipo == "listras":
        a[y % 6 < 2] = 90
    elif tipo == "granulado":
        a = np.clip(np.random.default_rng(1).normal(205, 40, (H, W)), 0, 255).astype(np.uint8)
    m = np.zeros_like(a); cv2.ellipse(m, (210, 210), (150, 180), 0, 0, 360, 1, -1); fora = np.full_like(a, 255); fora[::4] = 0; a = np.where(m > 0, a, fora)
    cv2.ellipse(a, (210, 210), (150, 180), 0, 0, 360, 0, 4); im = Image.fromarray(a).convert("RGB"); limpo = np.array(im.convert("L"))
    ImageDraw.Draw(im).text((210, 210), "HEY", font_size=46, fill="black", stroke_width=5, stroke_fill="white", anchor="mm")
    ys, xs = np.nonzero(np.abs(np.array(im.convert("L")).astype(int) - limpo) > 20); box = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    return im, limpo, {"id": 1, "kind": "text_bubble", "box": box, "bubble": [60, 30, 360, 390], "ocr": "HEY", "segments": []}


@pytest.mark.parametrize("tipo", ["pontos", "listras", "granulado"])
def test_balao_granulado_usa_o_espaco_e_mantem_a_textura(tipo):
    im, limpo, it = _balao(tipo); arr = np.array(im); q = reticula.achar(arr, it["box"], it["bubble"]); assert q is not None and reticula.granulado(arr, q, it["box"])
    lim, liso = render.clean(im, it, EST); x0, y0, x1, y1 = it["box"]; r = np.array(lim.convert("L"))[y0:y1, x0:x1].astype(float); o = limpo[y0:y1, x0:x1].astype(float)
    assert liso and abs(r.mean() - o.mean()) < 14 and abs(r.std() - o.std()) < 22          # nem mancha branca, nem resto de letra
    i = render.typeset(lim, it, "EI, PRECISO IMPEDI-LOS O QUANTO ANTES!", "", FONTE, EST); assert i["fit"] and i["size"] >= 24


def test_balao_branco_nao_passa_por_reticula():
    im, _, it = _balao("branco"); arr = np.array(im); q = reticula.achar(arr, it["box"], it["bubble"]); assert q is None or not reticula.granulado(arr, q, it["box"])
    lim = np.array(render.clean(im, it, EST)[0].convert("L")); x0, y0, x1, y1 = it["box"]; assert lim[y0:y1, x0:x1].min() > 240


def test_limpar_nao_apaga_o_cenario_em_volta():
    """A caixa do texto passa do balão: a retícula nos cantos continua lá."""
    y, x = np.mgrid[:400, :400]; a = np.full((400, 400), 255, np.uint8); a[((x + y) % 6 < 3) & ((x - y) % 6 < 3)] = 0
    cv2.ellipse(a, (200, 200), (120, 150), 0, 0, 360, 255, -1); cv2.ellipse(a, (200, 200), (120, 150), 0, 0, 355, 0, 2); antes = a.copy()
    im = Image.fromarray(a).convert("RGB"); ImageDraw.Draw(im).text((200, 200), "OH", font_size=60, fill="black", anchor="mm")
    lim = np.array(render.clean(im, {"id": 1, "kind": "text_bubble", "box": [95, 70, 305, 330], "bubble": [78, 48, 322, 352], "ocr": "OH"}, EST)[0].convert("L"))
    canto = np.s_[72:90, 97:115]; assert abs(int(lim[canto].mean()) - int(antes[canto].mean())) < 12 and lim[170:230, 150:250].min() > 240


def test_encaixe_nao_separa_nome_do_tratamento_nem_silaba_a_toa():
    f = render.Fonte(str(render.FONTS / FONTE), 30); ped = quebra.pedacos("AH, SUMIYAMA-SAN."); larg = f.largura("SUMIYAMA-SAN.") + 4
    assert quebra.equilibrar(ped, f, [larg] * 2) == ["AH,", "SUMIYAMA-SAN."]
    m = np.zeros((300, 200), np.uint8); cv2.ellipse(m, (100, 150), (90, 140), 0, 0, 360, 1, -1); a = encaixe.Area(m, 100)
    t, s, ls = encaixe.encaixar([("ENTENDIDO.", 0, ["", "hifen"])], lambda n: render.Fonte(str(render.FONTS / FONTE), n), a, 44, 10, 16)
    assert [l[0] for l in ls] == ["ENTENDIDO."] and s >= 22
