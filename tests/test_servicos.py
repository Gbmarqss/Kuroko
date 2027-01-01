"""IAs por chave (NVIDIA, Groq...), contra um servidor local que recusa pedidos como os serviços de verdade."""
import json, os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from kuroko import app as app_, config, custo, estudio, fila, limites, llm, registro, servicos
from kuroko.app import app

PEDIDO = [{"type": "text", "text": "[001#1] HELLO"}, {"type": "image", "source": {"media_type": "image/png", "data": "QUJD"}, "_alt": "2a leitura: HELLO"}]
BOA = json.dumps({"items": [{"ref": "001#1", "t": "OLÁ"}], "glossary": [], "chapter_summary": "ok"})
CHAVE = "nvapi-segredo-123456"


@pytest.fixture
def nuvem(isolado, monkeypatch):
    """(pedidos recebidos, respostas a dar em ordem: (código, texto do erro) ou o conteúdo da fala)."""
    vistos, fala = [], []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def manda(self, cod, d, **cab):
            b = (d if isinstance(d, str) else json.dumps(d)).encode(); self.send_response(cod); self.send_header("Content-Length", str(len(b)))
            for k, v in cab.items(): self.send_header(k.replace("_", "-"), v)
            self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            if self.headers.get("Authorization") == "Bearer chave-errada": return self.manda(401, "invalid key chave-errada")
            self.manda(200, {"data": [{"id": i} for i in ("vendor/zeta-70b", "vendor/alfa-8b", "vendor/embed-1")]})

        def do_POST(self):
            vistos.append((self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"]))))); r = fala.pop(0) if len(fala) > 1 else fala[0]
            if isinstance(r, tuple): return self.manda(*r[:2], **(r[2] if len(r) > 2 else {}))
            self.manda(200, {"choices": [{"message": {"content": r}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    s = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{s.server_port}/v1"; monkeypatch.setitem(servicos.SERVICOS, "nvidia", ("NVIDIA", url, "build.nvidia.com"))
    for v in (*servicos.VAR.values(), "MANGA_NVIDIA_MODEL", "MANGA_OUTRA_MODEL"): monkeypatch.setenv(v, ""); monkeypatch.delenv(v)
    monkeypatch.setenv("MANGA_RETRY_WAIT", "0"); servicos._JEITO.clear(); limites._MEMO.clear(); fila.ESGOTADAS.clear()
    yield vistos, fala, url
    s.shutdown(); s.server_close(); servicos._JEITO.clear(); limites._MEMO.clear()


@pytest.fixture
def pronta(nuvem, monkeypatch):
    monkeypatch.setenv(servicos.VAR["nvidia"], CHAVE); monkeypatch.setenv("MANGA_NVIDIA_MODEL", "vendor/alfa-8b"); return nuvem


def test_ajusta_o_pedido_e_lembra(pronta):
    vistos, fala, _ = pronta
    fala[:] = [(400, "max_tokens must be at most 8192"), (422, "response_format.type json_schema is not supported"), "<think>{hum}</think>```json\n" + BOA + "\n```"]
    assert llm.call_llm(PEDIDO, "nvidia")["items"][0]["t"] == "OLÁ"
    assert vistos[0][0] == f"Bearer {CHAVE}" and [v[1]["max_tokens"] for v in vistos] == [16000, 8192, 8192]
    assert [v[1]["response_format"]["type"] for v in vistos] == ["json_schema", "json_schema", "json_object"] and "chapter_summary" in vistos[2][1]["messages"][0]["content"]
    assert "2a leitura" in vistos[0][1]["messages"][1]["content"] and "QUJD" not in json.dumps(vistos[0][1])
    llm.call_llm(PEDIDO, "nvidia"); assert len(vistos) == 4 and vistos[3][1]["max_tokens"] == 8192      # não repete as recusas


def test_nome_novo_do_tamanho_e_json_ruim(pronta):
    vistos, fala, _ = pronta
    fala[:] = [(400, "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."), "Claro! Aqui está a tradução.", BOA]
    assert llm.call_llm(PEDIDO, "nvidia")["items"] and "max_completion_tokens" in vistos[1][1] and vistos[2][1]["response_format"]["type"] == "json_object"


def test_recusas(pronta):
    vistos, fala, _ = pronta
    fala[:] = [(401, "bad key")]
    with pytest.raises(RuntimeError, match="não aceitou a chave"): llm.call_llm(PEDIDO, "nvidia")
    assert len(vistos) == 1
    fala[:] = [(429, "slow down", {"Retry_After": "0"}), BOA]; assert llm.call_llm(PEDIDO, "nvidia")["items"]
    for r in ((402, "Insufficient Balance"), (429, "daily quota", {"Retry_After": "7200"})):
        fala[:] = [r]
        with pytest.raises(limites.LimiteIA) as e: llm.call_llm(PEDIDO, "nvidia")
        assert e.value.prov == "nvidia" and "(NVIDIA)" in str(e.value)
    vistos.clear(); fala[:] = [(400, "nope")]
    with pytest.raises(RuntimeError, match="nope"): llm.call_llm(PEDIDO, "nvidia")
    assert len(vistos) == 3      # cada formato uma vez, e para


def test_endereco():
    assert servicos.conferir_url(" https://a.com/v1/chat/completions ") == "https://a.com/v1" and servicos.conferir_url("http://192.168.0.5:8000/v1/")
    for u in ("http://a.com/v1", "ftp://a.com", "a.com/v1", "https://u:s@a.com", "https://a.com/v1?k=1", ""):
        with pytest.raises(ValueError): servicos.conferir_url(u)


def test_adicionar_usar_e_remover(nuvem, monkeypatch):
    vistos, fala, url = nuvem; fala[:] = [BOA]; cli = TestClient(app, base_url="http://127.0.0.1:8765"); monkeypatch.setenv("KUROKO_SEM_KEYRING", "1")
    ver = lambda **d: cli.post("/api/servicos/modelos", json=d)
    assert ver(id="nvidia").status_code == 400 and ver(id="nvidia", chave="com espaço").status_code == 400 and ver(id="xx", chave=CHAVE).status_code == 400
    assert ver(id="nvidia", chave=CHAVE).json() == {"modelos": ["vendor/alfa-8b", "vendor/zeta-70b"], "erro": ""}
    r = ver(id="nvidia", chave="chave-errada").json(); assert not r["modelos"] and "não aceitou" in r["erro"] and "chave-errada" not in r["erro"]
    assert cli.post("/api/servicos", json={"id": "nvidia", "chave": CHAVE, "modelo": ""}).status_code == 400 and not servicos.configurados()
    assert cli.post("/api/servicos", json={"id": "nvidia", "chave": CHAVE, "modelo": "vendor/alfa-8b"}).status_code == 200
    p = next(p for p in cli.get("/api/sistema").json()["provedores"] if p["id"] == "nvidia"); assert p["pronto"] and p["paga"] and CHAVE not in json.dumps(config.ler_cfg())
    assert config.ambiente()["MANGA_NVIDIA_MODEL"] == "vendor/alfa-8b" and registro.limpo(f"x {CHAVE} y") == "x *** y" and custo.TIPO["nvidia"] == "api"
    monkeypatch.setenv("MANGA_NVIDIA_MODEL", "vendor/alfa-8b"); monkeypatch.setenv("MANGA_TRIES", "3"); monkeypatch.delenv("MANGA_TIMEOUT", raising=False)
    assert estudio.testar_ia("nvidia")["texto"] == "OLÁ" and os.environ["MANGA_TRIES"] == "3" and "MANGA_TIMEOUT" not in os.environ
    assert [m["id"] for m in cli.get("/api/modelos/nvidia").json()["modelos"]] == ["vendor/alfa-8b", "vendor/zeta-70b"]
    assert cli.post("/api/servicos", json={"id": "nvidia", "modelo": "vendor/zeta-70b"}).status_code == 200 and config.ler_cfg()["modelos"]["nvidia"] == "vendor/zeta-70b"      # chave em branco: a guardada
    # a chave guardada da "outra" não vai para um endereço novo
    assert cli.post("/api/servicos", json={"id": "outra", "url": url, "chave": CHAVE, "modelo": "m"}).status_code == 200
    visto = []; monkeypatch.setattr(servicos, "listar", lambda sid, u, c: visto.append(c) or []); ver(id="outra", url=url); ver(id="outra", url="https://outro.com/v1"); assert visto == [CHAVE, servicos.SEM_CHAVE]
    for i in ("nvidia", "outra"): assert cli.delete(f"/api/servicos/{i}").status_code == 200
    assert not servicos.configurados() and config.ler("nvidia") is None and "nvidia" not in [p["id"] for p in cli.get("/api/sistema").json()["provedores"]]
