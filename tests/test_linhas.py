"""Leitura de balão linha por linha, e a frase deitada na lateral da página."""
import os
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from test_arquivos import como_lida
from test_editor import BASE, cap, cli, novas_paginas      # noqa: F401
from kuroko import desenho, linhas
from kuroko.render import FONTS


def balao(txt, tam=26, entre=6, fonte="ComicNeue-Bold.ttf", fundo="white", letra="black"):
    f = ImageFont.truetype(str(FONTS / fonte), tam); im = Image.new("RGB", (300, 260), fundo); d = ImageDraw.Draw(im)
    d.multiline_text((150, 130), txt, letra, font=f, anchor="mm", align="center", spacing=entre); return im


@pytest.mark.parametrize("txt, n", [("LET'S\nTAKE A\nBREAK.", 3), ("I\nTHINK...", 2), ("NOT\nAT\nALL.", 3), ("WAIT!", 1)])
@pytest.mark.parametrize("cores", [("white", "black"), ("black", "white")])
def test_nenhuma_linha_some(txt, n, cores):
    im = balao(txt, fundo=cores[0], letra=cores[1]); d = ImageDraw.Draw(im); d.line((0, 40, 60, 0), cores[1], 3)      # pedaço do contorno do balão
    assert len(linhas.faixas(np.asarray(im.convert("L")))[0]) == n


def test_acento_nao_junta_as_linhas():
    assert len(linhas.faixas(np.asarray(balao("PRAÇA\nVOCÊ É\nÂNGELO\nNÃO", entre=-3).convert("L")))[0]) == 4


def test_o_que_fica_de_cada_linha():
    def ler(txt, *lidas):
        return [t for _, t, _ in linhas.ler(balao(txt), lambda ims: list(lidas)[:len(ims)], lambda t: t == "SO")]
    assert ler("I\nTHINK...", ("1", .33), ("THINK...", .8)) == ["I", "THINK..."]
    assert ler("SO\nPLEASE", ("SO", .4), ("PLEASE", .9)) == ["SO", "PLEASE"] and ler("XQ\nPLEASE", ("XQ", .4), ("PLEASE", .9)) == ["PLEASE"]
    assert ler("AAA", ("............x.....", .6)) == [] and linhas.ler(Image.new("RGB", (80, 80), "white"), lambda ims: 1 / 0) == []


def test_frase_deitada_sai_no_mesmo_sentido(cli, cap):      # noqa: F811
    import json
    novas_paginas(cap, 1); como_lida(cap); x = Image.open(cap / "input" / "001.png").width - 60; f = cap / "work" / "001.json"; d = json.loads(f.read_text(encoding="utf-8")); it = d["items"][0]
    it.update(kind="text_free", bubble=None, box=[x, 20, x + 40, 420], em_pe=-90); it["segments"] = [{"text": it["ocr"], "box": it["box"], "conf": .9}]; d["items"] = [it]
    f.write_text(json.dumps(d)); cli.put(f"{BASE}/itens/001/{it['id']}", json={"translation": "O QUE ELE QUER COM ISSO?"})
    assert cli.post(f"{BASE}/paginas/001/desenhar").status_code == 200
    i = next(i for i in cli.get(BASE).json()["paginas"][0]["itens"] if i["id"] == it["id"]); assert i["giro"] == -90 and i["coube"] and i["tamanho"] >= 18
    cli.put(f"{BASE}/itens/001/{it['id']}", json={"desl": [4, 0]}); cli.post(f"{BASE}/paginas/001/desenhar")      # mover não desvira
    assert next(i for i in cli.get(BASE).json()["paginas"][0]["itens"] if i["id"] == it["id"])["giro"] == -90


@pytest.mark.skipif(os.environ.get("KUROKO_E2E") != "1", reason="usa o modelo de leitura de verdade")
def test_leitura_de_verdade(monkeypatch):
    from kuroko import ocr
    monkeypatch.setenv("MANGA_SRC_LANG", "en")
    for t in ("LET'S\nTAKE A\nBREAK.", "DO YOU MIND\nTALKING TO\nUS ABOUT\nIT?", "I\nTHINK...", "OH!", "NOW!", "YES."):
        assert ocr.ler_recorte(balao(t))["text"] == t.replace("\n", " ")
    lado = Image.new("RGB", (580, 50), "white"); ImageDraw.Draw(lado).text((10, 8), "WHAT DOES HE WANT FROM US?", "black", font=ImageFont.truetype(str(FONTS / "BebasNeue-Regular.ttf"), 34))
    for g in (90, -90):
        r = ocr.ler_recorte(lado.rotate(g, expand=True)); assert r["text"] == "WHAT DOES HE WANT FROM US?" and r["em_pe"] == -g
