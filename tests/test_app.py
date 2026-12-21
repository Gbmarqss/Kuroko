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
    png = io.BytesIO(); Image.new("RGB", (50, 80)).save(png, "PNG")
    r = cli.post("/api/obras/Minha Obra/capitulos", data={"numero": "3"},
                 files=[("arquivos", ("p2.png", png.getvalue(), "image/png")), ("arquivos", ("p10.png", png.getvalue(), "image/png"))])
    assert r.json() == {"id": "cap003", "paginas": 2}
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
