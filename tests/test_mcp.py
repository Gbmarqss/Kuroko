import json
from pathlib import Path
from kuroko import mcp
from conftest import pagina_falsa


def test_pendente_responder(isolado):
    lib = Path(isolado) / "lib"; c = pagina_falsa(lib)
    schema = {"properties": {"items": {"items": {"required": ["page", "id", "translation"]}}}}
    (c / "work" / "pendente_002-002.json").write_text(json.dumps({"prompt": "[002#1] HI", "arquivo_resposta": "llm_bloco_002-002.json", "schema": schema}))
    p = mcp.pendentes()
    assert p["total"] == 1 and p["blocos"][0]["capitulo"] == "cap001"
    bloco = p["blocos"][0]["bloco"]
    try:
        mcp.responder(bloco, {"items": [{"page": "002"}]}); assert False
    except ValueError as e:
        assert "sem os campos" in str(e)
    try:
        mcp.responder("../../fora.json", {"items": []}); assert False
    except ValueError:
        pass
    r = mcp.responder(bloco, {"items": [{"page": "002", "id": 1, "translation": "OI"}]})
    assert r["ok"] and (c / "work" / "llm_bloco_002-002.json").exists() and mcp.pendentes()["total"] == 0


def test_protocolo():
    assert mcp._tratar({"method": "initialize", "params": {}})["serverInfo"]["name"] == "kuroko"
    assert {t["name"] for t in mcp._tratar({"method": "tools/list"})["tools"]} == {"kuroko_pendentes", "kuroko_responder", "kuroko_redesenhar"}
