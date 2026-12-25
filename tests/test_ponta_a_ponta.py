"""Fluxo real pela interface: envia a página demo, detecta, lê, traduz (IA falsa), limpa, diagrama e gera o CBZ.

Baixa ~400 MB de modelos, então só roda com KUROKO_E2E=1 (o GitHub Actions liga)."""
import os, subprocess, sys, time, zipfile
from pathlib import Path
import pytest

RAIZ = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(os.environ.get("KUROKO_E2E") != "1", reason="defina KUROKO_E2E=1")


def test_traduz_pela_interface(isolado, cli_falsa):
    from fastapi.testclient import TestClient
    from kuroko import roteiro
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
    # editor: caixa apagada e refeita à mão é lida de novo, e a página se redesenha sozinha, sem passar pela fila
    from kuroko import fila
    try:
        alvo = max(itens[1:], key=lambda i: len(i["ocr_bruto"])); ids = {"ids": [alvo["id"]]}
        assert c.post(f"{base}/caixas/001/apagar", json=ids).status_code == 200
        nova = c.post(f"{base}/caixas/001", json={"box": alvo["box"]}).json()["id"]
        lido = c.post(f"{base}/caixas/001/{nova}/ler").json()["lido"]; assert lido.split()[0].lower() in alvo["ocr_bruto"].lower()
        c.put(f"{base}/itens/001/{nova}", json={"translation": "FEITO À MÃO"})
        it = next(i for i in c.post(f"{base}/paginas/001/desenhar").json()["pagina"]["itens"] if i["id"] == nova)
        assert it["usado"] == "FEITO À MÃO" and it["coube"] and it["balao"]
        j = c.post(f"{base}/caixas/001/traduzir", json={"ids": [nova]}).json()["job"]; esperar(j)
        assert next(i for i in c.get(base).json()["paginas"][0]["itens"] if i["id"] == nova)["traducao"].lower().startswith("claude")
        # página acrescentada depois
        assert c.post(f"{base}/paginas", data={"posicao": 0}, files=[("arquivos", ("x.png", pag.read_bytes(), "image/png"))]).json()["novas"] == ["001"]
        assert not c.get(base).json()["paginas"][0]["lida"]; esperar(c.post(f"{base}/renderizar", json={"paginas": ["001"]}).json())
        ps = c.get(base).json()["paginas"]; assert ps[0]["lida"] and ps[0]["traduzida"] and len(ps[0]["itens"]) >= 4 and any(i["humano"] and i["editado"]["translation"] == "OLÁ, CORAÇÃO!" for i in ps[1]["itens"])
        # sair para outros programas e voltar: PSD de todas as páginas e roteiro em Word
        r = c.post(f"{base}/psd"); assert r.status_code == 200, r.text
        assert {"001.psd", "002.psd"} <= set(zipfile.ZipFile(isolado / "lib" / nome / r.json()["arquivo"]).namelist())
        ls = [(l["codigo"], "", l["original"], "VEIO DO WORD" if l["codigo"] == "001#1" else l["traducao"], "") for l in roteiro.ler_roteiro("r.docx", c.get(f"{base}/roteiro.docx").content)]
        r = c.post(f"{base}/roteiro", data={"aplicar": "true"}, files={"arquivo": ("r.docx", roteiro.docx_bytes("", ls))}).json()
        assert [m["depois"] for m in r["mudam"]] == ["VEIO DO WORD"] and not r["perdidas"]; esperar(r["job"])
        assert next(i for i in c.get(base).json()["paginas"][0]["itens"] if i["id"] == 1)["usado"] == "VEIO DO WORD"
    finally:
        fila.ESTUDIO.desligar()
    cbz = next((isolado / "lib" / nome).glob("*.cbz"))
    assert "Cap001_p001.png" in zipfile.ZipFile(cbz).namelist()


def test_tira_com_o_detector_de_verdade(tmp_path):
    """Dois arquivos cortados no meio de um balão: o corte sai de cima dele e nenhum pixel muda."""
    import numpy as np
    from PIL import Image
    from kuroko import tira
    from kuroko.detect import detect
    subprocess.run([sys.executable, str(RAIZ / "docs" / "demo" / "gerar_pagina_demo.py"), str(tmp_path / "p")], check=True)
    im = Image.open(next((tmp_path / "p").glob("*.png"))).convert("RGB")
    a, b = next((d["box"][1], d["box"][3]) for d in detect(im) if d["label"] == "bubble")
    meio = (a + b) // 2; ent = tmp_path / "cap" / "input"; ent.mkdir(parents=True)
    im.crop((0, 0, im.width, meio)).save(ent / "001.png"); im.crop((0, meio, im.width, im.height)).save(ent / "002.png")
    assert tira.preparar(tmp_path / "cap")
    novas = [np.asarray(Image.open(p).convert("RGB")) for p in sorted(ent.glob("*.png"))]
    y = np.cumsum([n.shape[0] for n in novas])[:-1]
    assert np.array_equal(np.concatenate(novas), np.asarray(im)) and not any(a < c < b for c in y)
