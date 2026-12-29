import json
import pytest
from kuroko import llm

PEDIDO = [{"type": "text", "text": "[001#1] (text_bubble, ocr_conf=0.9) HELLO\n[001#2] (text_free, ocr_conf=0.5) BAM"},
          {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}, "_alt": "2ª leitura: BAM"}]


def _chamadas(log):
    return [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("prov,cli", [("claude-code", "claude"), ("codex", "codex"), ("antigravity", "agy")])
def test_cli_oficial(cli_falsa, monkeypatch, prov, cli):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy-sem-chave")
    llm.reset_stats()
    out = llm.call_llm(PEDIDO, prov)
    assert [r["translation"] for r in out["items"]] == [f"{cli} 1", f"{cli} 2"]
    c = _chamadas(cli_falsa)[-1]
    assert "kuroko-" in c["cwd"], "deve rodar numa pasta temporária própria"
    assert c["vazia"] or cli == "codex", "pasta vazia (o codex só recebe o schema e a resposta)"
    assert c["chave"] is None, "chave falsa não pode ir para o programa oficial"
    a = c["argv"]
    if cli == "claude":
        assert a[a.index("--tools") + 1] == "" and "--no-session-persistence" in a and "--strict-mcp-config" in a
    if cli == "codex":
        assert a[a.index("--sandbox") + 1] == "read-only" and "--image" in a
    if cli == "agy":
        assert "--sandbox" in a and json.loads(a[a.index("--settings") + 1]) == {"toolPermission": "request-review"}


def test_manual_fica_pendente():
    with pytest.raises(RuntimeError):
        llm.call_llm(PEDIDO, "manual")


def test_gemini_usa_endpoint_do_google(monkeypatch):
    import httpx
    visto = {}

    class R:
        status_code = 200
        def json(self):
            return {"choices": [{"message": {"content": '{"items": [], "glossary": [], "chapter_summary": "ok"}'}}], "usage": {}}

    def post(url, **kw):
        visto.update(url=url, auth=kw["headers"]["Authorization"]); return R()
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert llm.call_llm(PEDIDO, "gemini")["chapter_summary"] == "ok"
    assert visto["url"].startswith("https://generativelanguage.googleapis.com/") and visto["auth"] == "Bearer k"


def test_cmd_do_npm_vira_programa_real(tmp_path, monkeypatch):
    """O .cmd do npm não passa pelo cmd.exe, que cortaria o prompt na 1ª quebra de linha."""
    from kuroko import provedores as pv
    js = tmp_path / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
    js.parent.mkdir(parents=True); js.write_text("")
    exe = tmp_path / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True); exe.write_text("")
    monkeypatch.setattr(pv.shutil, "which", lambda n: "NODE")
    c = tmp_path / "codex.cmd"
    c.write_text('IF EXIST "%dp0%\\node.exe" (\n  SET "_prog=%dp0%\\node.exe"\n)\n"%_prog%"  "%dp0%\\node_modules\\@openai\\codex\\bin\\codex.js" %*\n')
    assert pv.comando(str(c)) == ["NODE", str(js)]
    c = tmp_path / "claude.cmd"
    c.write_text('"%dp0%\\node_modules\\@anthropic-ai\\claude-code\\bin\\claude.exe"   %*\n')
    assert pv.comando(str(c)) == [str(exe)]
    c = tmp_path / "outro.cmd"; c.write_text("@echo oi\n")
    with pytest.raises(RuntimeError):
        pv.comando(str(c))
    assert pv.comando("/usr/bin/claude") == ["/usr/bin/claude"]


def test_prompt_inteiro_chega_no_programa(cli_falsa):
    llm.call_llm([{"type": "text", "text": "[001#1] 日本語 → ação"}], "claude-code")
    a = _chamadas(cli_falsa)[-1]["argv"]
    assert a[a.index("--system-prompt") + 1] == llm.system_prompt()
    assert json.loads(a[a.index("--json-schema") + 1]) == llm.SCHEMA
