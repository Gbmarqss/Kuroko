"""Fluxo real pela interface: envia a página demo, detecta, lê, traduz (IA falsa), limpa, diagrama e gera o CBZ.

Baixa ~400 MB de modelos, então só roda com KUROKO_E2E=1 (o GitHub Actions liga)."""
import os, subprocess, sys, time, zipfile
from pathlib import Path
import pytest

RAIZ = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(os.environ.get("KUROKO_E2E") != "1", reason="defina KUROKO_E2E=1")


def test_traduz_pela_interface(isolado, cli_falsa):
    from fastapi.testclient import TestClient
    from kuroko.app import app
    pag = isolado / "paginas" / "001.png"
    subprocess.run([sys.executable, str(RAIZ / "docs" / "demo" / "gerar_pagina_demo.py"), str(pag.parent)], check=True)
    c = TestClient(app, base_url="http://127.0.0.1")
    nome = "Demo ação 日本"                                    # acento e japonês no caminho, como no uso real
    assert c.post("/api/obras", json={"nome": nome}).status_code == 200
    assert c.post(f"/api/obras/{nome}/capitulos", data={"numero": "1"},
                  files=[("arquivos", ("001.png", pag.read_bytes(), "image/png"))]).status_code == 200

    def esperar(j):
        fim = time.time() + 600
        while j["estado"] in ("na fila", "rodando") and time.time() < fim:
            time.sleep(1); j = c.get(f"/api/jobs/{j['id']}").json()
        assert j["estado"] == "concluído", "\n".join(j["log"])
    esperar(c.post(f"/api/obras/{nome}/traduzir", json={"capitulos": ["cap001"], "provedor": "claude-code"}).json())
    base = f"/api/obras/{nome}/cap/cap001"
    itens = c.get(base).json()["paginas"][0]["itens"]
    assert len(itens) >= 4 and any(i["traducao"].lower().startswith("claude") for i in itens)
    assert c.put(f"{base}/itens/001/{itens[0]['id']}", json={"translation": "OLÁ, CORAÇÃO!"}).status_code == 200
    esperar(c.post(f"{base}/renderizar", json={"paginas": ["001"]}).json())
    assert c.get(base).json()["paginas"][0]["itens"][0]["humano"]
    cbz = next((isolado / "lib" / nome).glob("*.cbz"))
    assert "Cap001_p001.png" in zipfile.ZipFile(cbz).namelist()
