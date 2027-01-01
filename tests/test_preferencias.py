"""Preferências, pasta de exportação, modelos e limite do plano (com programas de mentira: nada é chamado de verdade)."""
import json, os, sys, time, zipfile
from pathlib import Path

import pytest
from conftest import pagina_falsa, responder_tudo
from fastapi.testclient import TestClient
from PIL import Image

from kuroko import config, duvidas, economia, entrega, limites
from kuroko.app import app


@pytest.fixture
def cli(isolado):
    limites._MEMO.clear()
    return TestClient(app, base_url="http://127.0.0.1:8765")


@pytest.fixture
def capitulo(isolado):
    c = pagina_falsa(Path(os.environ["KUROKO_LIB"])); responder_tudo(c)
    return c


def _pronto(c):
    (c / "output").mkdir(exist_ok=True)
    for f in (c / "input").iterdir():
        Image.new("RGB", (40, 60), "white").save(c / "output" / f"{f.stem}.png")


def _falso(tmp_path, monkeypatch, nome, corpo):
    """Põe no PATH um programa com este nome."""
    d = tmp_path / "bin"; d.mkdir(exist_ok=True); py = d / f"{nome}_falso.py"; py.write_text(corpo, encoding="utf-8")
    if os.name == "nt":
        js = d / "node_modules" / nome / "cli.js"; js.parent.mkdir(parents=True, exist_ok=True)
        js.write_text(f"const r=require('child_process').spawnSync({json.dumps(sys.executable)},[{json.dumps(str(py))},...process.argv.slice(2)],"
                      "{stdio:'inherit',env:{...process.env,PYTHONUTF8:'1'}});process.exit(r.status)", encoding="utf-8")
        (d / f"{nome}.cmd").write_text(f'@"%dp0%\\node_modules\\{nome}\\cli.js" %*\r\n', encoding="utf-8")
    else:
        f = d / nome; f.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8"); f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ['PATH']}")


# ------------------------------------------------------------------ leitura
def test_letra_lida_como_numero(monkeypatch):
    assert duvidas.parece_letra("YOU DON'T NEED TO! 100 111") == "100 111"
    assert duvidas.parece_letra("111 BE BACK") == "111"
    for normal in ("ROOM 101.5 IS OPEN", "I HAVE 1000 YEN", "WE PAID $100 FOR IT", "100", "100,000 PEOPLE CAME", "IT'S 3 O'CLOCK"):
        assert not duvidas.parece_letra(normal), normal
    m = duvidas.motivos({"original": "YOU DON'T NEED TO! 100 111", "bruto": "YOU DON'T NEED TO! 100 111", "texto": "NÃO PRECISA!", "acao": "translate", "balao": True})
    assert [x["cod"] for x in m] == ["leitura"] and "100 111" in m[0]["texto"]
    monkeypatch.setenv("MANGA_SRC_LANG", "en")
    i = {"flags": [], "ocr": "YOU DON'T NEED TO! 100 111", "ocr_conf": .9}; assert economia.duvidoso(i)
    assert economia.precisa_ver(i, i["ocr"]) and not economia.precisa_ver(i, "YOU DON'T NEED TO! I'LL GO!")       # a imagem só vai se a 2ª leitura também errar


# ------------------------------------------------------------------ preferências
def test_preferencias_gravadas_e_conferidas(cli):
    assert cli.get("/api/prefs").json() == {}
    assert cli.post("/api/config", json={"prefs": {"vista_rev": "lado"}}).status_code == 200
    assert cli.post("/api/config", json={"prefs": {"interface": "125", "tipos": ["cbz", "pdf"]}}).status_code == 200
    assert cli.get("/api/prefs").json() == {"vista_rev": "lado", "interface": "125", "tipos": ["cbz", "pdf"]}
    for ruim in ({"vista_rev": "xx"}, {"outra": "1"}, {"tipos": []}, {"tipos": ["exe"]}, {"tipos": "cbz"}, {"interface": ["100"]}):
        assert cli.post("/api/config", json={"prefs": ruim}).status_code == 400, ruim


# ------------------------------------------------------------------ aprovar sem texto
def test_aprovar_tudo_com_traducao_apagada_deixa_o_balao_sem_texto(cli, capitulo):
    from kuroko import revisao
    url = "/api/obras/Obra Teste/cap/cap001"; pg = cli.get(url).json()["paginas"][0]; i = pg["itens"][0]
    _pronto(capitulo); cli.put(f"{url}/itens/{pg['id']}/{i['id']}", json={"translation": ""})
    assert cli.post(f"{url}/aprovar", json={}).status_code == 200
    novo = next(x for x in cli.get(url).json()["paginas"][0]["itens"] if x["id"] == i["id"])
    assert novo["editado"]["action"] == "limpar" and not novo["conferir"]
    assert revisao.prontos(revisao.ler(capitulo / "work"))


# ------------------------------------------------------------------ pasta de exportação
def test_entregar_na_pasta_geral_e_na_da_obra(cli, capitulo, tmp_path):
    raiz = capitulo.parents[1]; url = "/api/obras/Obra Teste/cap/cap001"; corpo = {"tipos": ["cbz", "png"]}
    assert cli.post(f"{url}/entregar", json=corpo).status_code == 409                     # ainda sem páginas prontas
    _pronto(capitulo)
    assert cli.post(f"{url}/entregar", json=corpo).status_code == 400                     # nenhuma pasta escolhida
    from kuroko.app import _titulo_cap
    nome = _titulo_cap(raiz, "cap001"); (raiz / f"{nome}.cbz").write_bytes(b"cbz")
    geral = tmp_path / "rede" / "saida"
    assert cli.post("/api/config", json={"pasta_exportar": str(geral)}).status_code == 200
    r = cli.post(f"{url}/entregar", json=corpo).json(); d = geral / "Obra Teste"
    assert r["arquivos"] == [f"{nome}.cbz", f"{nome} - PNG.zip"] and (d / f"{nome}.cbz").read_bytes() == b"cbz"
    assert zipfile.ZipFile(d / f"{nome} - PNG.zip").namelist() and sorted(p.name for p in d.iterdir()) == sorted(r["arquivos"])     # sem sobra
    so = tmp_path / "so desta"
    assert cli.put("/api/obras/Obra Teste/pasta-exportar", json={"pasta": str(so)}).json()["destino"] == str(so)
    cli.post(f"{url}/entregar", json={"tipos": ["cbz"]}); assert (so / f"{nome}.cbz").exists()
    assert cli.put("/api/obras/Obra Teste/pasta-exportar", json={"pasta": ""}).json()["destino"] == str(d)


def test_pasta_que_nao_da_para_usar(cli, tmp_path):
    f = tmp_path / "arquivo"; f.write_text("x")
    for ruim in ("relativa/pasta", str(f / "dentro")):
        r = cli.post("/api/config", json={"pasta_exportar": ruim}); assert r.status_code == 400, ruim
    assert not config.ler_cfg().get("pasta_exportar")
    with pytest.raises(ValueError, match="rede"):
        entrega.conferir(str(f / "dentro"))


# ------------------------------------------------------------------ modelos
def test_modelo_escolhido_chega_em_quem_chama_a_ia(cli, monkeypatch):
    for v in limites.VARIAVEIS["claude-code"]:
        monkeypatch.delenv(v, raising=False)
    assert cli.post("/api/config", json={"modelo": {"provedor": "claude-code", "id": "haiku"}}).status_code == 200
    env = config.ambiente(); assert [env[v] for v in limites.VARIAVEIS["claude-code"]] == ["haiku", "haiku"]
    monkeypatch.setenv("MANGA_CLAUDE_CODE_MODEL", "opus"); assert config.ambiente()["MANGA_CLAUDE_CODE_MODEL"] == "opus"        # o do sistema vale mais
    for ruim in ("--dangerously-skip-permissions", "a b", "x;y", "-p"):
        assert cli.post("/api/config", json={"modelo": {"provedor": "codex", "id": ruim}}).status_code == 400, ruim
    cli.post("/api/config", json={"modelo": {"provedor": "claude-code", "id": ""}})
    assert "MANGA_CLAUDE_CODE_MODEL_ESC" not in config.ambiente()


# ------------------------------------------------------------------ limite do plano
def test_limite_do_claude_code(cli, tmp_path, monkeypatch):
    rel = {"type": "assistant", "usage_report": {"rate_limits": {"limits": [
        {"kind": "session", "group": "session", "percent": 62, "resets_at": "2030-01-01T18:00:00Z", "scope": None},
        {"kind": "weekly_scoped", "group": "weekly", "percent": 91.4, "resets_at": None, "scope": {"model": {"display_name": "Opus"}}}]}}}
    _falso(tmp_path, monkeypatch, "claude", f"import sys\nassert sys.argv[1:3] == ['-p', '/usage']\nprint('lixo')\nprint({json.dumps(json.dumps(rel))})\n")
    r = cli.get("/api/uso/claude-code").json()
    assert [(x["nome"], x["usado"]) for x in r["linhas"]] == [("Sessão (5 h)", 62), ("Semana · Opus", 91)] and r["linhas"][0]["volta"] > time.time() and not r["erro"]
    assert limites._do_texto("Current session: 42% used · resets 3pm\nCurrent week (all models): 7% used")[0] == {"nome": "Sessão (5 h)", "usado": 42, "volta": None, "texto": "3pm"}


def test_limite_e_modelos_do_codex(cli, tmp_path, monkeypatch):
    _falso(tmp_path, monkeypatch, "codex", """import json, sys
assert sys.argv[1:] == ["app-server"]
for l in sys.stdin:
    d = json.loads(l)
    if "id" not in d: continue
    r = {"initialize": {}, "account/rateLimits/read": {"rateLimits": {"primary": {"usedPercent": 25, "windowDurationMins": 300, "resetsAt": 1900000000},
         "secondary": {"usedPercent": 80, "windowDurationMins": 10080, "resetsAt": None}}},
         "model/list": {"data": [{"id": "a", "model": "gpt-x", "displayName": "GPT X", "hidden": False}, {"id": "b", "model": "velho", "hidden": True}]}}[d["method"]]
    print(json.dumps({"method": "aviso"})); print(json.dumps({"id": d["id"], "result": r}), flush=True)
""")
    assert [(x["nome"], x["usado"]) for x in cli.get("/api/uso/codex").json()["linhas"]] == [("Sessão (5 h)", 25), ("Semana", 80)]
    assert cli.get("/api/modelos/codex").json()["modelos"] == [{"id": "gpt-x", "nome": "GPT X"}]


def test_limite_e_modelos_do_antigravity(cli, tmp_path, monkeypatch):
    _falso(tmp_path, monkeypatch, "agy", """import sys
print({"usage": "Group   Limit   Remaining   Resets\\nGemini   5 hour   70%   resets in 2h\\nGemini   Weekly   30/120   resets in 3d",
       "models": "gemini-3-pro   Gemini 3 Pro\\nFail to read"}[sys.argv[1]])
""")
    assert [(x["nome"], x["usado"], x["texto"]) for x in cli.get("/api/uso/antigravity").json()["linhas"]] == [("Gemini · 5 hour", 30, "2h"), ("Gemini · Weekly", 75, "3d")]
    assert cli.get("/api/modelos/antigravity").json()["modelos"] == [{"id": "gemini-3-pro", "nome": "Gemini 3 Pro"}]


def test_limite_sem_resposta_e_memoria(cli, monkeypatch):
    vezes = []
    def um(): vezes.append(1); raise RuntimeError("fora do ar")
    monkeypatch.setitem(limites.USO, "codex", um)
    assert "fora do ar" in limites.uso("codex")["erro"]; limites.uso("codex", agora=True); assert len(vezes) == 1      # não insiste a cada tela
    limites._MEMO["codex"]["quando"] -= 60; limites.uso("codex"); assert len(vezes) == 1
    limites.envelhecer("codex"); limites.uso("codex"); assert len(vezes) == 2                                          # houve chamada à IA: confere de novo
    assert limites.uso("local") ["informa"] is False


# ------------------------------------------------------------------ previsão e MCP
def test_texto_em_japones_em_obra_latina_nao_conta_como_gasto(capitulo):
    from kuroko import custo
    for f in capitulo.glob("work/llm_*.json"):
        f.unlink()
    (capitulo / "work" / "respostas.json").unlink(missing_ok=True); f = capitulo / "work" / "001.json"; d = json.loads(f.read_text(encoding="utf-8"))
    for it in d["items"]:
        it["ocr"] = "ドドド"; it["flags"] = []
    f.write_text(json.dumps(d), encoding="utf-8"); assert custo.sem_resposta(capitulo) == 0


def test_mcp_aceita_bloco_em_que_nada_se_traduz(capitulo):
    from kuroko import mcp
    w = capitulo / "work"; (w / "pendente_x.json").write_text(json.dumps({"schema": economia.SCHEMA, "arquivo_resposta": "llm_bloco_x.json"}), encoding="utf-8")
    bloco = str((w / "pendente_x.json").relative_to(mcp._lib()))
    with pytest.raises(ValueError):
        mcp.responder(bloco, {"items": []})
    mcp.responder(bloco, {"items": [], "fora": ["001#1"]})
    assert json.loads((w / "llm_bloco_x.json").read_text(encoding="utf-8"))["items"][0]["action"] == "keep"
