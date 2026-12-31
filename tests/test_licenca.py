import base64, importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from kuroko import app as a, licenca

RAIZ = Path(__file__).parents[1]


@pytest.fixture
def vendas(tmp_path, monkeypatch):
    """O script de quem vende, com pasta e módulo descartáveis."""
    spec = importlib.util.spec_from_file_location("licencas", RAIZ / "scripts" / "licencas.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    mod = tmp_path / "licenca.py"; mod.write_text((RAIZ / "kuroko" / "licenca.py").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(m, "PASTA", tmp_path / "vendas"); monkeypatch.setattr(m, "MODULO", mod)
    monkeypatch.setattr(licenca, "PUBLICA", m.criar("senha de teste"))
    return m


@pytest.fixture
def cli():
    with TestClient(a.app, base_url="http://127.0.0.1") as c:
        yield c


ROTAS = [("psd", {}), ("prova/link", {}), ("roteiro", {"files": {"arquivo": ("r.csv", b"x")}})]


def test_sem_venda_tudo_liberado(cli, monkeypatch):
    monkeypatch.setattr(licenca, "PUBLICA", ""); e = cli.get("/api/licenca").json()
    assert e["liberado"] and not e["venda"]
    for r, kw in ROTAS:
        assert cli.post(f"/api/obras/Nada/cap/cap001/{r}", **kw).status_code == 404            # passa pela licença e só não acha a obra
    assert cli.post("/api/licenca", json={"chave": "KUROKO-x"}).status_code == 400


def test_chave_libera_e_remover_trava(cli, vendas):
    for r, kw in ROTAS:
        assert cli.post(f"/api/obras/Nada/cap/cap001/{r}", **kw).status_code == 402
    assert cli.delete("/api/obras/Nada/cap/cap001/prova/link").status_code == 404                # encerrar um link nunca depende de licença
    chave = vendas.emitir("Editora Ação", 0, "senha de teste")
    r = cli.post("/api/licenca", json={"chave": f"  {chave[:40]}\r\n{chave[40:]} "}); assert r.status_code == 200
    assert r.json()["liberado"] and r.json()["licenca"]["nome"] == "Editora Ação"
    for rota, kw in ROTAS:
        assert cli.post(f"/api/obras/Nada/cap/cap001/{rota}", **kw).status_code == 404
    assert not cli.delete("/api/licenca").json()["liberado"]


def test_chave_mexida_de_outro_ou_vencida(vendas):
    chave = vendas.emitir("Ana", 14, "senha de teste"); b = bytearray(base64.urlsafe_b64decode(chave[7:] + "==="))
    d = json.loads(b[64:]); d["ate"] = ""; falsa = licenca.montar(d, lambda _: bytes(b[:64]))
    outra = licenca.montar(d, Ed25519PrivateKey.generate().sign)
    for x in (falsa, outra, chave[:-6], "KUROKO-", "KUROKO-é", "", None, "qualquer coisa"):
        with pytest.raises(licenca.Invalida):
            licenca.ativar(x)
    assert licenca.ativar(chave)["licenca"]["ate"] == (date.today() + timedelta(days=14)).isoformat()


def test_vence_no_dia_seguinte(vendas, monkeypatch):
    licenca.ativar(vendas.emitir("Ana", 1, "senha de teste"))

    class Dia(date):
        hoje = date.today() + timedelta(days=1)

        @classmethod
        def today(cls):
            return cls.hoje
    monkeypatch.setattr(licenca, "date", Dia); assert licenca.estado()["liberado"]
    Dia.hoje += timedelta(days=1); e = licenca.estado(); assert not e["liberado"] and e["licenca"]["vencida"]


def test_script_protege_a_chave_secreta(vendas):
    pem = (vendas.PASTA / "chave-secreta.pem"); assert b"ENCRYPTED" in pem.read_bytes()
    assert f'PUBLICA = "{licenca.PUBLICA}"' in vendas.MODULO.read_text(encoding="utf-8")
    if sys.platform != "win32":
        assert pem.stat().st_mode & 0o077 == 0
    for f in (lambda: vendas.criar("outra senha longa"), lambda: vendas.emitir("Ana", 0, "errada")):
        with pytest.raises(SystemExit):
            f()
    vendas.emitir("Ação", 0, "senha de teste"); vendas.emitir("Bia", 0, "senha de teste")
    assert len((vendas.PASTA / "emitidas.csv").read_text(encoding="utf-8-sig").splitlines()) == 3


def test_repositorio_sem_chave_secreta():
    import subprocess
    r = subprocess.run(["git", "grep", "-lE", "BEGIN (ENCRYPTED )?PRIVATE KEY"], cwd=RAIZ, capture_output=True, text=True)
    assert [f for f in r.stdout.split() if f != "tests/test_licenca.py"] == []
