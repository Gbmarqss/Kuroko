"""Cota da IA no fim (para, espera ou troca), consumo, registro de erros e painel de auditoria."""
import json, os, time
from datetime import datetime
from pathlib import Path

import pytest
from conftest import pagina_falsa
from fastapi.testclient import TestClient

from kuroko import app as app_, config, consumo, estudio, fila, limites, llm, provedores, registro
from kuroko.app import app

PEDIDO = [{"type": "text", "text": "[001#1] HELLO"}]
PRONTAS = [{"id": i, "pronto": p} for i, p in (("codex", True), ("claude-code", True), ("antigravity", False), ("openrouter", True), ("local", False), ("manual", True))]


@pytest.fixture
def cli(isolado):
    fila.JOBS.clear(); fila.ESGOTADAS.clear(); limites._MEMO.clear(); registro._VISTOS.clear()
    yield TestClient(app, base_url="http://127.0.0.1:8765")
    fila.JOBS.clear(); fila.ESGOTADAS.clear()


def sem_cota(log, **quem):
    Path(f"{log}.semcota").write_text(json.dumps(quem), encoding="utf-8")


def esperar(j, *estados, s=15):
    fim = time.time() + s
    while j.estado not in estados and time.time() < fim:
        time.sleep(.02)
    assert j.estado in estados, (j.estado, j.log)
    return j


# ------------------------------------------------------------------ reconhecer
def test_mensagens_de_cota_e_hora_da_volta():
    ag = datetime(2026, 3, 3, 14, 0).timestamp(); d = lambda *a: datetime(2026, *a).timestamp()
    for t, volta in (("You've hit your 5-hour limit · resets 12:30am (America/Sao_Paulo)", d(3, 4, 0, 30)), ("You've hit your limit · resets 4pm (Europe/Berlin)", d(3, 3, 16, 0)),
                     ("You've hit your weekly limit · resets Mar 5, 4pm (X)", d(3, 5, 16, 0)), ("You've hit your usage limit. Try again in 3 days 4 hours 12 minutes.", ag + 3 * 86400 + 4 * 3600 + 720),
                     ("You've hit your usage limit. Try again at 3:05 PM.", d(3, 3, 15, 5)), (f"Claude AI usage limit reached|{int(ag) + 900}", ag + 900),
                     ('429 RESOURCE_EXHAUSTED "retryDelay": "35s"', ag + 35), ("Your credit balance is too low", None), ("Insufficient credits", None)):
        assert limites.estourou(t) and limites.volta_de(t, ag) == volta, t
    for t in ("Server is temporarily limiting requests (not your usage limit)", "maximum context length exceeded", "JSON inválido", "exceeded max_output_tokens limit", "connection reset"):
        assert not limites.estourou(t), t


@pytest.mark.parametrize("prov,nome", [("claude-code", "claude"), ("codex", "codex"), ("antigravity", "agy")])
def test_programa_sem_cota(cli, cli_falsa, prov, nome):
    volta = int(time.time()) + 5000; sem_cota(cli_falsa, **{nome: volta})
    with pytest.raises(limites.LimiteIA) as e:
        llm.call_llm(PEDIDO, prov)
    assert e.value.prov == prov and e.value.volta > time.time() + 3000 and (nome != "claude" or e.value.volta == volta)
    sem_cota(cli_falsa); llm.call_llm(PEDIDO, prov); h = consumo.resumo()
    assert (h["hoje"]["pedidos"], h["hoje"]["falhas"]) == (2, 1) and h["ultimos"][1]["limite"] and h["ultimos"][0]["ok"]


@pytest.mark.parametrize("prov", ["claude-code", "codex"])
def test_chave_guardada_nao_toma_o_lugar_do_plano(cli, cli_falsa, monkeypatch, prov):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY"):
        monkeypatch.setenv(k, "chave-de-verdade")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    llm.call_llm(PEDIDO, prov)
    assert json.loads(Path(cli_falsa).read_text().splitlines()[-1])["chave"] is None
    assert not {"ANTHROPIC_AUTH_TOKEN", "CODEX_API_KEY"} & set(provedores._env_limpo())
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://exemplo"); assert "ANTHROPIC_AUTH_TOKEN" in provedores._env_limpo()


def test_testar_diz_qual_cota_acabou(cli, cli_falsa, monkeypatch):
    for fala, parte in (("Credit balance is too low", "conta de API sem crédito"), ("You're out of extra usage", "uso extra"), ("You're out of usage credits. Run /usage-credits", "uso extra"),
                        ("Extra usage is required", "uso extra"), ("You've hit your limit · turn on extra usage", "O limite de uso acabou (Claude)")):
        sem_cota(cli_falsa, claude=fala)
        with pytest.raises(ValueError) as e:
            estudio.testar_ia("claude-code")
        assert parte in str(e.value) and fala in str(e.value) and "/login" not in str(e.value)
    monkeypatch.setenv("FAKE_CLI_AUTH", '{"loggedIn": true, "authMethod": "claude.ai", "apiKeySource": "/login managed key"}')
    with pytest.raises(ValueError, match="/login"):
        estudio.testar_ia("claude-code")
    monkeypatch.setitem(limites.USO, "claude-code", lambda: []); assert "chave de API" in limites.uso("claude-code")["erro"]


def test_para_no_primeiro_bloco_sem_cota(isolado, monkeypatch, tmp_path):
    n = []

    def cai(*a, **k):
        n.append(1); raise limites.LimiteIA("codex", "acabou")
    monkeypatch.setattr(llm, "call_llm", cai); monkeypatch.setattr(llm, "ocr_alt", lambda c: "OI")
    pgs = [{"page": f"{p:03d}", "size": [900, 900], "items": [{"id": i, "kind": "text_bubble", "box": [10, 10 + 60 * i, 200, 50 + 60 * i], "ocr": f"HELLO THERE NUMBER {p} {i}", "ocr_conf": .99, "flags": []} for i in range(1, 9)]} for p in range(1, 40)]
    with pytest.raises(limites.LimiteIA):
        llm.review_translate(pgs, {"series": "X", "lang": "en"}, tmp_path, "codex", {}, True, set())
    assert len(n) == 1


# ------------------------------------------------------------------ fila
@pytest.fixture
def motor(cli, monkeypatch):
    """Operário de mentira: sem["codex"] = hora da volta; quem não está em `sem` termina o capítulo."""
    c = pagina_falsa(Path(os.environ["KUROKO_LIB"])); sem, quem = {}, []

    def rodar(jid, args, env, linha, cancelado=None, passo=None, **k):
        p = args[args.index("--provider") + 1]; quem.append(p)
        if p in sem:
            linha(limites.LimiteIA(p, volta=sem[p]).linha()); return 1
        linha("=== pronto em 1s"); return 0
    monkeypatch.setattr(fila.OPERARIO, "rodar", rodar); monkeypatch.setattr(app_, "estado_provedores", lambda conferir=False: PRONTAS)
    monkeypatch.setattr(limites, "uso", lambda *a, **k: {"linhas": []}); monkeypatch.setattr(fila, "PASSO", .05)
    nova = lambda prov="codex", tipo="traduzir": (lambda j: (fila.enfileirar(j), j)[1])(fila.Job(c.parent.parent.name, "Obra Teste", [c.name], prov, True, tipo=tipo))
    return sem, quem, nova


def test_pausa_e_pergunta(cli, motor):
    sem, quem, nova = motor; sem["codex"] = time.time() + 7200; j = esperar(nova(), "pausado"); i = cli.get("/api/jobs?ativos=true").json()[0]
    assert i["estado"] == "pausado" and "ChatGPT" in i["limite"]["texto"] and i["limite"]["volta"] == int(sem["codex"]) and not i["limite"]["esperar"]
    k = esperar(nova(), "pausado"); assert quem == ["codex"]                              # a segunda nem tenta
    assert cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "trocar", "provedor": "manual"}).status_code == 400
    assert cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "trocar", "provedor": "codex"}).status_code == 400
    assert cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "trocar", "provedor": "claude-code"}).status_code == 200
    esperar(j, "concluído"); esperar(k, "concluído"); assert j.trocas and "Claude" in j.trocas[0] and k.provider == "claude-code"      # a decisão vale para todas
    assert cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "parar"}).status_code == 409


def test_redesenhar_nao_depende_de_cota(motor):
    sem, quem, nova = motor; fila.ESGOTADAS["codex"] = time.time() + 999
    esperar(nova(tipo="redesenhar"), "concluído")


def test_parar_e_tentar_de_novo(cli, motor):
    sem, quem, nova = motor; sem["codex"] = time.time() + 7200; j = esperar(nova(), "pausado")
    cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "parar"}); assert j.estado == "interrompido" and not j.limite
    sem.clear(); cli.post(f"/api/jobs/{j.id}/retomar"); esperar(j, "concluído"); assert quem == ["codex", "codex"]


def test_espera_a_cota_voltar(cli, motor):
    sem, quem, nova = motor; sem["codex"] = time.time() + 7200; j = esperar(nova(), "pausado")
    cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "esperar"}); assert j.limite["esperar"] and j.limite["tentar"] >= sem["codex"]
    d = json.loads((config.pasta_config() / "fila.json").read_text(encoding="utf-8"))[0]; assert d["estado"] == "pausado" and d["limite"]["esperar"]      # fechar e abrir continua esperando
    time.sleep(.2); assert j.estado == "pausado" and len(quem) == 1
    j.limite["tentar"] = 0; esperar(j, "na fila", "rodando", "pausado"); fim = time.time() + 5
    while len(quem) < 2 and time.time() < fim:
        time.sleep(.02)
    esperar(j, "pausado"); assert len(quem) == 2 and j.limite["esperar"] and j.limite["tentar"] > time.time()      # ainda sem cota: continua esperando
    sem.clear(); j.limite["tentar"] = 0; esperar(j, "concluído")


def test_troca_sozinho(cli, motor, monkeypatch):
    sem, quem, nova = motor; testadas = []
    monkeypatch.setattr(fila.ESTUDIO, "pedir", lambda fn, provedor: testadas.append(provedor))
    assert cli.post("/api/config", json={"limite": {"acao": "trocar", "ias": ["manual"]}}).status_code == 400
    assert cli.post("/api/config", json={"limite": {"acao": "trocar", "ias": None}}).status_code == 200
    sem["codex"] = time.time() + 7200; j = esperar(nova(), "concluído", "pausado"); assert j.estado == "concluído" and quem == ["codex", "claude-code"] and testadas == ["claude-code"]
    sem["claude-code"] = time.time() + 3600; fila.ESGOTADAS.clear(); quem.clear(); j = esperar(nova(), "pausado", "concluído")
    assert j.estado == "pausado" and quem == ["codex", "claude-code"]                     # a que cobra por uso (OpenRouter) não entra sem permissão
    cli.post("/api/config", json={"limite": {"acao": "trocar", "ias": ["openrouter"]}}); fila.ESGOTADAS.clear(); quem.clear(); esperar(nova(), "concluído"); assert quem == ["codex", "openrouter"]


def test_troca_pula_a_que_nao_responde(cli, motor, monkeypatch):
    sem, quem, nova = motor; sem["codex"] = time.time() + 7200

    def falha(fn, provedor):
        raise RuntimeError("faça login primeiro")
    monkeypatch.setattr(fila.ESTUDIO, "pedir", falha); config.salvar_cfg(limite={"acao": "trocar", "ias": None}); j = esperar(nova(), "pausado")
    assert quem == ["codex"] and j.provider == "codex" and any("não pôde assumir" in e["texto"] for e in registro.ultimos())


# ------------------------------------------------------------------ registro e painel
def test_registro_sem_segredos_e_limitado(cli, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "chave-bem-secreta-123")
    registro.anotar("teste", f"falhou com chave-bem-secreta-123 e sk-abcdefghij1234 em {Path.home() / 'x'}", "Authorization: Bearer abc.def\napi_key=zzz999 fulano@exemplo.com")
    t = (registro.pasta() / "erros.log").read_text(encoding="utf-8")
    assert not any(s in t for s in ("secreta", "abcdefghij", "abc.def", "zzz999", "fulano@", str(Path.home()))) and "~" in t
    registro.anotar("teste", "igual"); registro.anotar("teste", "igual"); assert sum(e["texto"] == "igual" for e in registro.ultimos()) == 1
    for i in range(400):
        registro.anotar("teste", f"erro {i}", "x" * 7000)
    fs = list(registro.pasta().iterdir()); assert len(fs) <= registro.GUARDADOS + 1 and sum(f.stat().st_size for f in fs) < registro.TAMANHO * 4.2
    assert registro.ultimos(1)[0]["texto"] == "erro 399"


def test_falhas_vao_para_o_registro(cli, motor, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(app_.config, "versao", lambda: 1 / 0); r = cli.get("/api/app"); assert r.status_code == 500 and "registro de erros" in r.json()["erro"]
    assert cli.get("/api/obras/nao-existe").status_code == 404
    cli.post("/api/registro", json={"texto": "x is not a function", "detalhe": "editor.js:10"})
    es = registro.ultimos(); assert [e["onde"] for e in es] == ["tela", "interface"] and "ZeroDivisionError" in es[1]["detalhe"]


def test_tarefa_com_erro_guarda_o_motivo(motor, monkeypatch):
    sem, quem, nova = motor
    monkeypatch.setattr(fila.OPERARIO, "rodar", lambda jid, args, env, linha, *a, **k: (linha("Traceback (most recent call last):"), linha("ValueError: modelo corrompido"), 1)[-1])
    esperar(nova(), "erro"); fim = time.time() + 5
    while not registro.ultimos() and time.time() < fim:
        time.sleep(.02)
    e = registro.ultimos()[0]; assert "modelo corrompido" in e["texto"] and "Traceback" in e["detalhe"]


def test_painel(cli):
    consumo.anotar("codex", "codex:padrão", 1200, 300, 4.2); d = cli.get("/api/auditoria").json(); m = d["maquina"]
    assert 0 <= m["cpu"] <= 100 and 0 < m["mem_usada"] < m["mem_total"] and m["disco"]["livre"] > 0
    assert any(p["nome"] == "Interface" and p["mem"] > 1e6 for p in d["processos"]) and d["ia"]["hoje"]["in"] == 1200 and d["ia"]["modelos"][0]["ia"] == "codex"
    (config.pasta_config() / "uso-ia.jsonl").open("a").write("lixo\n{}\n"); assert consumo.resumo()["hoje"]["pedidos"] == 1


def test_de_verdade_para_e_continua_com_outra(cli, cli_falsa, monkeypatch):
    """O processo de tradução real e programas de mentira: o Claude fica sem cota no segundo capítulo e o ChatGPT termina."""
    from test_arquivos import como_lida
    cs = [pagina_falsa(Path(os.environ["KUROKO_LIB"]), cap=f"cap00{i}") for i in (1, 2)]; [como_lida(c) for c in cs]
    chamou = lambda: [json.loads(l)["cli"] for l in cli_falsa.read_text().splitlines()] if cli_falsa.exists() else []
    try:
        pedir = lambda **d: cli.post("/api/obras/Obra Teste/traduzir", json=d)
        r = pedir(capitulos=["cap001"], provedor="claude-code"); assert r.status_code == 200, r.text
        esperar(fila.JOBS[r.json()["id"]], "concluído", "erro", "pausado", s=90); antes = len(chamou()); assert antes
        volta = int(time.time()) + 3600; sem_cota(cli_falsa, claude=volta); j = fila.JOBS[pedir(capitulos=["cap001", "cap002"], provedor="claude-code").json()["id"]]
        esperar(j, "pausado", "erro", "concluído", s=90); assert j.estado == "pausado" and j.feitos == 1 and j.limite["volta"] == volta and len(chamou()) == antes + 1
        cli.post(f"/api/jobs/{j.id}/limite", json={"acao": "trocar", "provedor": "codex"}); esperar(j, "concluído", "erro", "pausado", s=90)
        assert j.estado == "concluído" and not j.aviso and chamou()[antes + 1:].count("claude") == 0 and "codex" in chamou()
        assert (cs[1] / "output" / "001.png").exists() and consumo.resumo()["ultimos"][0]["onde"] == "Obra Teste, cap. 002"
    finally:
        fila.OPERARIO.desligar()
