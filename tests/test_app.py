import io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from conftest import pagina_falsa


@pytest.fixture
def cli(isolado):
    from kuroko.app import app
    return TestClient(app, base_url="http://127.0.0.1")


def test_bloqueia_outros_hosts_e_origens(isolado):
    from kuroko.app import app
    assert TestClient(app, base_url="http://evil.com").get("/api/obras").status_code == 403
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.post("/api/obras", json={"nome": "X"}, headers={"Origin": "http://evil.com"}).status_code == 403


def test_obra_capitulo_e_envio(cli):
    assert cli.post("/api/obras", json={"nome": "Minha Obra", "lang": "ja", "to": "pt-br"}).json() == {"id": "Minha Obra"}
    png = io.BytesIO(); Image.new("RGB", (60, 80)).save(png, "PNG")
    r = cli.post("/api/obras/Minha Obra/capitulos", data={"numero": "3"},
                 files=[("arquivos", ("p2.png", png.getvalue(), "image/png")), ("arquivos", ("p10.png", png.getvalue(), "image/png"))])
    assert r.json() == {"id": "cap003", "paginas": 2, "formato": "pagina", "adivinhou": True}
    o = cli.get("/api/obras/Minha Obra").json()
    assert o["lang"] == "ja" and o["capitulos"][0]["etapa"] == "novo"
    assert cli.post("/api/obras/Minha Obra/capitulos", data={"numero": "3"}, files=[("arquivos", ("a.png", png.getvalue(), "image/png"))]).status_code == 409


def test_editor_edita_qc_e_aprova(cli, isolado):
    pagina_falsa(Path(isolado) / "lib")
    base = "/api/obras/Obra Teste/cap/cap001"
    d = cli.get(base).json()
    its = d["paginas"][0]["itens"]
    assert its[0]["traducao"] == "OLÁ!" and its[1]["acao"] == "pendente"
    cli.put(f"{base}/itens/001/1", json={"translation": "OI!", "estado": "revisado"})
    assert cli.put(f"{base}/itens/001/1", json={"estado": "inventado"}).status_code == 400
    assert cli.put(f"{base}/itens/001/1", json={"font": "../../segredo.ttf"}).status_code == 400
    q = cli.post(f"{base}/qc", json={"page": "001", "x": 10, "y": 20, "texto": "cortado"}).json()
    cli.put(f"{base}/qc/{q['id']}", json={"estado": "corrigido"})
    cli.post(f"{base}/paginas/001/aprovar", json={"aprovada": True})
    d = cli.get(base).json()
    assert d["paginas"][0]["itens"][0]["editado"]["translation"] == "OI!" and d["qc"][0]["estado"] == "corrigido"
    assert d["paginas"][0]["aprovada"]


def test_caminhos_invalidos(cli):
    assert cli.get("/api/obras/..%2F..%2Fetc").status_code in (400, 404)
    assert cli.get("/api/obras/X/cap/../img/input/001.png").status_code in (400, 404)


@pytest.mark.parametrize("nome", ["..", ".", " .. ", "/../", "..."])
def test_obra_nao_sai_da_biblioteca(cli, isolado, nome):
    assert cli.post("/api/obras", json={"nome": nome}).status_code == 400
    assert not (Path(isolado) / "biblia.json").exists()


def test_obra_com_nome_japones(cli):
    nome = "ブラックジャック → ação"
    assert cli.post("/api/obras", json={"nome": nome}).json() == {"id": nome}
    assert cli.get("/api/obras").json()[0]["nome"] == nome


def test_editar_desfaz_aprovacao(cli, isolado):
    pagina_falsa(Path(isolado) / "lib")
    base = "/api/obras/Obra Teste/cap/cap001"
    aprovada = lambda: cli.get(base).json()["paginas"][0]["aprovada"]
    cli.post(f"{base}/paginas/001/aprovar", json={"aprovada": True})
    cli.put(f"{base}/itens/001/1", json={"nota": "x", "estado": "revisado"})
    assert aprovada()                                   # não muda o desenho
    r = cli.put(f"{base}/itens/001/1", json={"translation": "OUTRO"})
    assert r.json()["pagina_aprovada"] is False and not aprovada()
    cli.post(f"{base}/paginas/001/aprovar", json={"aprovada": True})
    cli.put(f"{base}/itens/001/1", json={"translation": "OUTRO"})
    assert aprovada()                                   # salvar o mesmo texto não desfaz


@pytest.mark.parametrize("ruim", ["p2.png", "p2.zip"])
def test_arquivo_corrompido_nao_trava_capitulo(cli, ruim):
    cli.post("/api/obras", json={"nome": "O"})
    png = io.BytesIO(); Image.new("RGB", (50, 80)).save(png, "PNG")
    boa = ("arquivos", ("p1.png", png.getvalue(), "image/png"))
    enviar = lambda *f: cli.post("/api/obras/O/capitulos", data={"numero": "1"}, files=list(f))
    r = enviar(boa, ("arquivos", (ruim, b"lixo", "application/octet-stream")))
    assert r.status_code == 400 and ruim in r.text
    assert enviar(boa).status_code == 200


def test_capa_da_obra(cli, isolado):  # noqa: F811
    from PIL import Image
    import io
    b = io.BytesIO(); Image.new("RGB", (800, 1200), "white").save(b, "PNG")
    o = cli.post("/api/obras", json={"nome": "Capa #1"}).json()["id"]; assert next(x for x in cli.get("/api/obras").json() if x["id"] == o)["capa"] == ""
    r = cli.post(f"/api/obras/{o.replace('#', '%23')}/capitulos", data={"numero": "1"}, files={"arquivos": ("001.png", b.getvalue(), "image/png")}); assert r.status_code == 200, r.text
    u = next(x for x in cli.get("/api/obras").json() if x["id"] == o)["capa"]; r = cli.get(u)
    assert r.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(r.content)).size == (400, 600)


def test_fontes_e_tema(cli, monkeypatch):  # noqa: F811
    from kuroko import app as a
    nome = cli.get("/api/fontes").json()[0]; assert cli.get(f"/api/fontes/{nome}").content[:4] in (b"\0\1\0\0", b"OTTO", b"true")
    assert cli.get("/api/fontes/FONTES.md").status_code == 404 and cli.get("/api/fontes/..%2Fapp.py").status_code == 404
    foi = []; monkeypatch.setitem(a.VIVOS, "tema", foi.append)
    assert cli.post("/api/config", json={"tema": "claro"}).status_code == 200 and foi == ["claro"] and cli.post("/api/config", json={"tema": "x\nfrente"}).status_code == 400 and foi == ["claro"]


def test_icone_nao_vira_texto_na_tela():
    """'...${ICO.x}...' entre aspas simples aparece cru para quem usa; tem de ser crase."""
    import re
    for f in (Path(__file__).parents[1] / "kuroko" / "web").glob("*.js"):
        ruins = [ln for ln in f.read_text(encoding="utf-8").splitlines() if re.search(r"""[?:(,=] *'<[^'`]*\$\{""", ln)]
        assert not ruins, (f.name, ruins[0][:160])
