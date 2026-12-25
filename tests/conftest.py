import json, os, sys, stat
from pathlib import Path
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


@pytest.fixture(autouse=True)
def isolado(tmp_path, monkeypatch):
    """Cada teste com biblioteca, configuração e chaves próprias (nada do usuário é tocado)."""
    monkeypatch.setenv("KUROKO_LIB", str(tmp_path / "lib"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    monkeypatch.setenv("KUROKO_SEM_KEYRING", "1")
    for k in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    yield tmp_path


@pytest.fixture
def cli_falsa(tmp_path, monkeypatch):
    """Cria executáveis falsos de claude/codex/agy; devolve o caminho do log das chamadas."""
    log = tmp_path / "cli.log"; monkeypatch.setenv("FAKE_CLI_LOG", str(log))
    script = RAIZ / "tests" / "stubs" / "fake_cli.py"
    for nome in ("claude", "codex", "agy"):
        if os.name == "nt":
            exe = tmp_path / f"{nome}.cmd"
            js = tmp_path / "node_modules" / nome / "cli.js"; js.parent.mkdir(parents=True)
            js.write_text("const r=require('child_process').spawnSync(" + json.dumps(sys.executable) + ",[" + json.dumps(str(script))
                          + ",...process.argv.slice(2)],{stdio:'inherit',env:{...process.env,FAKE_CLI:'" + nome + "'}});process.exit(r.status)",
                          encoding="utf-8")
            exe.write_text(f'@"%dp0%\\node_modules\\{nome}\\cli.js" %*\r\n')
        else:
            exe = tmp_path / nome
            exe.write_text(f'#!/bin/sh\nFAKE_CLI={nome} exec "{sys.executable}" "{script}" "$@"\n')
            exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv(f"MANGA_{nome.upper()}_BIN", str(exe))
    return log


def pagina_falsa(lib: Path, obra="Obra Teste", cap="cap001"):
    """Obra com um capítulo de 1 página já lida pelo OCR (sem rodar modelos)."""
    import json
    from PIL import Image
    c = lib / obra / "capitulos" / cap
    (c / "input").mkdir(parents=True); (c / "work").mkdir()
    Image.new("RGB", (400, 600), "white").save(c / "input" / "001.png")
    (lib / obra / "biblia.json").write_text(json.dumps({"series": obra}))
    (c / "work" / "001.json").write_text(json.dumps({"page": "001", "size": [400, 600], "items": [
        {"id": 1, "kind": "text_bubble", "box": [10, 10, 200, 80], "bubble": [5, 5, 210, 90], "ocr": "HELLO!", "ocr_conf": 0.9, "flags": []},
        {"id": 2, "kind": "text_free", "box": [50, 300, 150, 340], "ocr": "BAM", "ocr_conf": 0.8, "flags": []}]}))
    (c / "work" / "llm_bloco_001-001.json").write_text(json.dumps({"items": [
        {"page": "001", "id": 1, "ocr_fixed": "HELLO!", "action": "translate", "translation": "OLÁ!", "short": "OI!",
         "confidence": 0.95, "needs_image": False, "note": "", "is_sfx": False}], "glossary": [], "chapter_summary": ""}))
    return c


def responder_tudo(cap: Path):
    """Todos os textos lidos do capítulo passam a ter resposta da IA guardada."""
    import json
    its = [{"page": f.stem, "id": i["id"]} for f in (cap / "work").glob("[0-9][0-9][0-9].json") for i in json.loads(f.read_text(encoding="utf-8"))["items"]]
    (cap / "work" / "llm_extra_001-001.json").write_text(json.dumps({"items": its}))
