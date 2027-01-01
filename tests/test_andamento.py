"""A pessoa precisa saber em que pé está, e uma tradução que falhou não pode parecer pronta."""
import json, re
import pytest
from conftest import pagina_falsa
from test_app import cli  # noqa: F401
from test_base_v1 import _esperar, fila  # noqa: F401
from kuroko import andamento, config


def _cap():
    """Página já lida, como a detecção grava."""
    c = pagina_falsa(config.biblioteca()); f = c / "work" / "001.json"; d = json.loads(f.read_text()); d.update(sfx_checked=True, sfx_suspeitos=[])
    for it in d["items"]:
        it.update(refined=True, segments=[{"box": it["box"], "text": it["ocr"], "conf": 0.9}], bubble=it.get("bubble"), det_score=0.9)
    f.write_text(json.dumps(d)); return c


def _l(**k):
    return andamento.MARCA + json.dumps({"fase": "", "feito": 0, "total": 0, "texto": "", **k})


def test_porcentagem_e_tempo_que_falta(monkeypatch):
    rel = [100.0]; monkeypatch.setattr(andamento.time, "time", lambda: rel[0]); a = andamento.Andamento(); assert a.pct() == 0 and a.info() is None
    vistos = []
    for n, s in ((0, 0), (1, 60), (2, 10), (3, 10)):             # a 1ª página demora mais: carrega os modelos
        rel[0] += s; a.receber(_l(fase="ler", feito=n, total=10)); vistos.append(a.pct())
    assert vistos == sorted(vistos) and a.info()["falta"] == 70; rel[0] += 5; assert a.info()["falta"] == 65
    a.receber(_l(texto="Preparando o modelo")); assert a.info()["feito"] == 3 and a.info()["texto"]
    for f in ("ia", "letrear", "arquivos"):
        a.receber(_l(fase=f, feito=0, total=4)); assert a.pct() > vistos[-1]; vistos.append(a.pct())
    assert a.info()["segundos"] == 0 and a.pct() < 100


def test_ia_que_falha_vira_erro_e_nao_capitulo_pronto(fila, monkeypatch):      # noqa: F811
    monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); c = _cap(); (c / "work" / "llm_bloco_001-001.json").unlink()
    j = fila.Job("Obra Teste", "Obra Teste", ["cap001"], "claude-code", True); fila.enfileirar(j); _esperar(j, ["erro", "concluído"])
    assert j.estado == "erro" and "nenhum texto foi traduzido" in j.info()["etapa"] and "Claude Code" in j.info()["etapa"] and not list(c.parents[1].glob("*.cbz"))
    assert not any(andamento.MARCA in l for l in j.log)


def test_so_textos_mantidos_nao_conta_como_traduzido(fila, monkeypatch):      # noqa: F811
    monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); f = _cap() / "work" / "llm_bloco_001-001.json"; d = json.loads(f.read_text()); d["items"][0]["action"] = "keep"; f.write_text(json.dumps(d))
    j = fila.Job("Obra Teste", "Obra Teste", ["cap001"], "claude-code", True); fila.enfileirar(j); _esperar(j, ["erro", "concluído"]); assert j.estado == "erro" and "nenhum texto" in j.info()["etapa"]


def test_falha_em_parte_avisa_e_deixa_pedir_o_resto(fila, monkeypatch, cli_falsa):      # noqa: F811
    import os
    bom = os.environ["MANGA_CLAUDE_BIN"]; monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); _cap()
    j = fila.Job("Obra Teste", "Obra Teste", ["cap001"], "claude-code", True); fila.enfileirar(j); _esperar(j, ["erro", "concluído"])
    assert j.estado == "concluído" and "ficaram no original" in j.aviso and j.info()["pct"] == 100
    fila.JOBS.clear(); fila.restaurar(); j = fila.JOBS[j.id]; assert j.aviso                       # o aviso sobrevive a fechar o programa
    monkeypatch.setenv("MANGA_CLAUDE_BIN", bom); fila.retomar(j); _esperar(j, ["concluído"]); assert not j.aviso, j.log


def test_testar_a_ia(cli, cli_falsa, monkeypatch):      # noqa: F811
    from kuroko import fila as f
    try:
        r = cli.post("/api/ia/claude-code/testar"); assert r.status_code == 200 and r.json()["texto"].lower().startswith("claude"), r.text
        monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); r = cli.post("/api/ia/claude-code/testar"); assert r.status_code >= 400 and "Claude Code" in r.text and "Traceback" not in r.text
        assert cli.post("/api/ia/manual/testar").status_code == 400
    finally:
        f.ESTUDIO.desligar()


def test_atualizar_nao_deixa_a_tela_velha(cli):      # noqa: F811
    r = cli.get("/"); v = config.versao(); assert r.headers["cache-control"] == "no-cache" and f'src="/static/{v}/app.js"' in r.text
    ends = re.findall(r'"(/static/[^"]+)"', r.text); assert ends and all(e.startswith(f"/static/{v}/") for e in ends)
    for e in [*ends, "/static/icone.png", f"/static/{v}/editor.js"]:
        x = cli.get(e); assert x.status_code == 200 and x.headers["cache-control"] == "no-cache", e
