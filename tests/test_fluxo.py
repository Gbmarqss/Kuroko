"""O caminho de quem usa: importar vários capítulos, aprovar de uma vez e exportar sem etapa a mais."""
import io, json, os, time, zipfile
import pytest
from PIL import Image
from test_arquivos import como_lida
from test_editor import BASE, cap, cli, novas_paginas  # noqa: F401
from kuroko import desenho, importar, revisao


@pytest.mark.parametrize("nomes, esperado", [
    (["Black Jack ni Yoroshiku - Cap. 027 [PT].cbz", "Black Jack ni Yoroshiku - Cap. 028.5.zip"], {"Black Jack ni Yoroshiku": ["27", "28.5"]}),
    (["Foo 1044.cbz", "Foo 1045.cbz", "Bar c003 (2001).cbz"], {"Foo": ["1044", "1045"], "Bar": ["3"]}),
    (["20th Century 05.cbz"], {"20th Century": ["5"]}), (["Foo 2 5.cbz", "Foo 2 6.cbz", "Bar 700.cbz"], {"Foo 2": ["5", "6"], "Bar": ["700"]}),
    (["Foo 2 - 015 - Parte 3.cbz", "Foo 2 - 016 - Parte 1.cbz"], {"Foo 2": ["15", "16"]}),
    (["foo-bar-chapter-26-1.zip"], {"Foo Bar": ["26.1"]}), (["[Grupo] Foo v02 ch15v2.cbz"], {"Foo": ["15"]}), (["Foo c001-008.cbz"], {"Foo": ["1"]}), (["Foo (Cap 12).cbz"], {"Foo": ["12"]}),
    (["Foo Vol 03.cbz"], {"Foo": ["3"]}), (["Solo_Foo_Ep_110.cbz"], {"Solo Foo": ["110"]}), (["第12話/1.png"], {"": ["12"]}), (["나혼자 3화.cbz"], {"나혼자": ["3"]}),
    (["Foo/Cap 01/001.png", "Foo/Cap 01/002.png", "Foo/Cap 10 - O fim/1.jpg", "Foo/Cap 2/1.webp"], {"Foo": ["1", "2", "10"]}),
    (["Mangás/Foo/01.cbz", "Mangás/Foo/02.cbz", "Mangás/Bar/Vol 1/Chapter 3/1.png"], {"Foo": ["1", "2"], "Bar": ["3"]}),
    (["001.png", "002.png"], {"": [""]}), (["Foo/001.png"], {"Foo": [""]}), (["Foo\\Cap 7\\1.png"], {"Foo": ["7"]}),
])
def test_numero_e_obra_pelo_nome(nomes, esperado):
    assert {o["nome"]: [c["numero"] for c in o["capitulos"]] for o in importar.planejar(nomes)["obras"]} == esperado


def test_plano_junta_imagens_e_diz_o_que_ficou_de_fora(cli, cap):      # noqa: F811
    r = cli.post("/api/importar/plano", json={"caminhos": ["A/Cap 1/10.png", "A/Cap 1/2.png", "A/Cap 1/Thumbs.db", "A/Cap 2.cbr", "__MACOSX/A/x.png"]}).json()
    assert r["ignorados"] == ["Cap 2.cbr"] and r["obras"] == [{"nome": "A", "capitulos": [{"numero": "1", "nome": "Cap 1", "arquivos": [1, 0], "paginas": 2}]}]
    assert r["estante"] == [{"id": "Obra Teste", "nome": "Obra Teste", "numeros": ["001"]}] and cli.post("/api/importar/plano", json={"caminhos": [3]}).status_code == 400


def test_pacote_com_pastas_fica_na_ordem(cli, cap):      # noqa: F811
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for nome, cor in (("p2/1.png", 200), ("p1/10.png", 100), ("p1/2.png", 50), ("../p0/1.png", 10)):
            i = io.BytesIO(); Image.new("RGB", (40, 60), (cor, 0, 0)).save(i, "PNG"); z.writestr(nome, i.getvalue())
    r = cli.post("/api/obras/Obra Teste/capitulos", data={"numero": "2"}, files=[("arquivos", ("v.cbz", b.getvalue()))]); assert r.json()["paginas"] == 4
    d = cap.parent / "cap002" / "input"; assert sorted(f.name for f in d.iterdir()) == [f"{k:03d}.png" for k in range(1, 5)]
    assert [Image.open(d / f"{k:03d}.png").getpixel((0, 0))[0] for k in range(1, 5)] == [10, 50, 100, 200]


def _desenhadas(cli, cap, n):      # noqa: F811
    novas_paginas(cap, n); como_lida(cap)
    for k in range(1, n + 1):
        assert cli.post(f"{BASE}/paginas/{k:03d}/desenhar").status_code == 200


def test_aprovar_tudo_de_uma_vez(cli, cap):      # noqa: F811
    _desenhadas(cli, cap, 3); res = lambda: cli.get("/api/obras/Obra Teste").json()["capitulos"][0]
    fila = lambda: [(p["id"], i["id"]) for p in cli.get(BASE).json()["paginas"] for i in p["itens"] if i["conferir"]]
    for k in (1, 2):
        cli.put(f"{BASE}/itens/00{k}/1", json={"ocr_fixed": "ARE YOU 12?"})
    antes = fila(); sem = [(p["id"], i["id"]) for p in cli.get(BASE).json()["paginas"] for i in p["itens"] if any(m["cod"] == "sem_traducao" for m in i["motivos"])]
    assert set(sem) < set(antes)
    r = cli.post(f"{BASE}/aprovar", json={}).json(); assert r["paginas"] == 3 and r["revisar"] == len(sem) and fila() == sem and res()["aprovadas"] == 3      # balão vazio não some
    cli.put(f"{BASE}/itens/001/1", json={"translation": "TEM 21"}); assert fila() == sorted([("001", 1), *sem]) and res()["aprovadas"] == 2        # só o que mudou volta
    cli.post(f"{BASE}/aprovar", json={"aprovada": False}); assert res()["aprovadas"] == 0 and set(fila()) >= set(antes)
    assert "Páginas aprovadas" not in [k["texto"] for k in cli.get(f"{BASE}/exportar").json()["checks"]]                                       # aprovar é opcional


def test_arquivos_acompanham_as_edicoes_sem_fila_nem_ia(cli, cap, monkeypatch):      # noqa: F811
    from kuroko import fila
    assert cli.post(f"{BASE}/arquivos").status_code == 409                                  # nada traduzido ainda
    _desenhadas(cli, cap, 2); root = cap.parents[1]; cbz = root / "Obra Teste - Cap. 001 [PT-BR].cbz"
    tarefas = set(fila.JOBS)
    with fila.OPERARIO.vez:                                                                 # outro capítulo traduzindo: não espera
        assert cli.post(f"{BASE}/arquivos").json() == {"refeito": True} and cli.post(f"{BASE}/arquivos").json() == {"refeito": False}
        pag = lambda: zipfile.ZipFile(cbz).read("Cap001_p002.jpg"); a = pag(); assert (root / "Obra Teste - Cap. 001 [PT-BR] - prova.pdf").exists()
        cli.put(f"{BASE}/itens/002/1", json={"translation": "MUDOU"}); assert desenho.atrasadas(cap) == ["002"]           # editou e fechou antes de desenhar
        m = (cap / "output" / "001.png").stat().st_mtime_ns; assert cli.post(f"{BASE}/arquivos").json() == {"refeito": True} and pag() != a
        assert not desenho.atrasadas(cap) and (cap / "output" / "001.png").stat().st_mtime_ns == m                       # a outra página fica como está
        cli.post(f"{BASE}/historico/desfazer"); assert desenho.atrasadas(cap) == ["002"]; cli.post(f"{BASE}/arquivos"); assert pag() == a
        cli.put(f"{BASE}/itens/002/1", json={"nota": "x"}); cli.post(f"{BASE}/aprovar", json={}); assert cli.post(f"{BASE}/arquivos").json() == {"refeito": False}
    assert set(fila.JOBS) == tarefas; assert all(not x["desatualizado"] for x in cli.get(f"{BASE}/exportar").json()["arquivos"])


def test_cbz_sai_no_formato_em_que_a_pagina_chegou(tmp_path):
    import numpy as np
    from PIL import Image
    from kuroko import batch
    from kuroko.app import _salvar_imagens
    a = np.full((400, 300, 3), 255, np.uint8); a[::4, ::4] = 0; a[150:250, 100:200] = np.random.default_rng(1).integers(0, 255, (100, 100, 1)); im = Image.fromarray(a); arqs = []
    for f in ("JPEG", "PNG", "WEBP"):
        b = io.BytesIO(); im.save(b, f, quality=95); arqs.append((f"x.{f}", b.getvalue()))
    cap = tmp_path / "Obra" / "capitulos" / "cap001"; _salvar_imagens(cap / "input", arqs); (cap / "output").mkdir()
    for p in sorted((cap / "input").glob("*.png")):
        Image.open(p).save(cap / "output" / p.name)
    z = zipfile.ZipFile(batch.package("Obra", "1", sorted((cap / "output").glob("*.png")), "", "", tmp_path / "o.cbz")); ns = [n for n in z.namelist() if n != "ComicInfo.xml"]
    assert ns == ["Cap001_p001.jpg", "Cap001_p002.png", "Cap001_p003.jpg"]
    assert np.array_equal(np.asarray(Image.open(z.open(ns[1]))), a)                                          # PNG continua sem perda
    d = np.asarray(Image.open(z.open(ns[0])).convert("RGB"), int) - np.asarray(Image.open(cap / "output" / "001.png").convert("RGB"), int)
    assert (d ** 2).mean() < 6
