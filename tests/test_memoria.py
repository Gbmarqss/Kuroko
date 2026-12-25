"""Memória da obra: estilo, correções que viram exemplo, troca de termo em todos os capítulos e previsão de custo."""
import json, shutil

import pytest
from test_arquivos import como_lida, esperar
from test_editor import BASE, cap, cli, novas_paginas  # noqa: F401

from kuroko import biblia, custo, llm, memoria, revisao

OBRA = "/api/obras/Obra Teste"
GLOS = [{"term": "Guild", "pt": "Guilda"}, {"term": "Demon King", "pt": "Rei Demônio"}]


def falas(cap, *pares, glossario=GLOS):
    """Troca o texto das páginas falsas: [(original, tradução da IA)], uma por página."""
    if len(pares) > 1 and not (cap / "work" / "002.json").exists():
        novas_paginas(cap, len(pares))
    w = cap / "work"; its = json.loads((w / "respostas.json").read_text(encoding="utf-8"))
    for r, (o, t) in zip(sorted((r for r in its if r["id"] == 1), key=lambda r: r["page"]), pares):
        r.update(ocr_fixed=o, translation=t); f = w / f"{r['page']}.json"; d = json.loads(f.read_text(encoding="utf-8"))
        next(i for i in d["items"] if i["id"] == 1)["ocr"] = o; f.write_text(json.dumps(d), encoding="utf-8")
        (w / f"llm_bloco_{r['page']}-{r['page']}.json").write_text(json.dumps({"items": [x for x in its if x["page"] == r["page"]]}), encoding="utf-8")
    for n in ("respostas.json", "traducao.json"):
        (w / n).write_text(json.dumps(its), encoding="utf-8")
    bp = cap.parents[1] / "biblia.json"; b = json.loads(bp.read_text(encoding="utf-8")); b["glossary"] = glossario; bp.write_text(json.dumps(b), encoding="utf-8")
    como_lida(cap)


# ------------------------------------------------------------------ estilo
def test_estilo_vai_para_a_ia_e_e_conferido(monkeypatch):
    monkeypatch.setenv("MANGA_DST_LANG", "pt-br"); e = memoria.conferir_estilo({"tratamento": "voce", "honorificos": "adaptar", "recado": " sem palavrão ", "x": 1})
    assert e == {"tratamento": "voce", "honorificos": "adaptar", "recado": "sem palavrão"} and memoria.conferir_estilo({"tratamento": "vós", "recado": ""}) == {}
    p = llm.chapter_payload([], {"estilo": e, "correcoes": [("GO!", "VAI!", "BORA!")]}); assert "VOCÊ" in p and "sem palavrão" in p and "BORA!" in p
    assert memoria.fora_do_estilo("TU VAIS, KEN-KUN?", e) == ["estilo da obra: “TU”, mas o tratamento é você", "estilo da obra: honorífico “-KUN”"]
    assert not memoria.fora_do_estilo("VOCÊ VAI À TUMBA, ESTUDANTE", e) and memoria.fora_do_estilo("VOCÊ VAI?", {"tratamento": "tu"}) and not memoria.fora_do_estilo("TU VAIS, KEN-KUN?", None)
    monkeypatch.setenv("MANGA_DST_LANG", "en"); assert "VOCÊ" not in memoria.estilo_para_ia(e) and not memoria.fora_do_estilo("TU", e)      # você/tu só em português
    with pytest.raises(ValueError):
        memoria.conferir_estilo({"recado": "x" * 601})


def test_mudar_o_estilo_nao_manda_de_volta_o_que_ja_foi_respondido(tmp_path, monkeypatch):
    pedidos = []
    def ia(content, prov, *a, **k):
        pedidos.append(content[0]["text"]); return {"items": [{"page": "001", "id": 1, "ocr_fixed": "HI", "translation": "TU VAIS?", "action": "translate", "confidence": .9, "needs_image": False, "note": ""}], "glossary": [], "chapter_summary": ""}
    monkeypatch.setattr(llm, "call_llm", ia); pgs = [{"page": "001", "size": [9, 9], "items": [{"id": 1, "kind": "text_bubble", "box": [0, 0, 5, 5], "ocr": "HI", "ocr_conf": .99, "flags": []}]}]
    conf = lambda est: llm.review_translate(pgs, {"estilo": est}, tmp_path, "codex", {})["items"][0]["confidence"]
    assert conf({}) == .9 and conf({"tratamento": "voce"}) == .9 and len(pedidos) == 1
    (tmp_path / "llm_bloco_001-001.json").unlink(); (tmp_path / "llm_blocos.json").unlink(missing_ok=True)
    for f in tmp_path.glob("llm_*.json"):
        f.unlink()
    assert conf({"tratamento": "voce"}) == .5 and "VOCÊ" in pedidos[1] and conf({}) == .5 and len(pedidos) == 2


def test_tela_salva_estilo(cli, cap):
    assert cli.put(f"{OBRA}/estilo", json={"tratamento": "tu", "recado": "oi"}).json() == {"tratamento": "tu", "recado": "oi"}
    o = cli.get(OBRA).json(); assert o["estilo"]["tratamento"] == "tu" and o["correcoes"] == 0
    assert cli.put(f"{OBRA}/estilo", json={"recado": "x" * 700}).status_code == 400 and cli.get(OBRA).json()["estilo"]["recado"] == "oi"


# ------------------------------------------------------------------ correções
def test_correcoes_viram_exemplo(cli, cap):
    falas(cap, ("GO!", "VAI!"), ("STOP", "PARE"), ("GO!", "VAI!")); w = cap / "work"
    cli.put(f"{BASE}/itens/001/1", json={"translation": "BORA!"}); cli.put(f"{BASE}/itens/002/1", json={"translation": "pare"})      # só a caixa mudou: não ensina nada
    cli.put(f"{BASE}/itens/003/1", json={"translation": "BORA!"})
    assert memoria.correcoes(w) == [("GO!", "VAI!", "BORA!")] and cli.get(OBRA).json()["correcoes"] == 1      # repetida conta uma vez
    assert cli.get(f"{OBRA}/correcoes").json() == [{"original": "GO!", "ia": "VAI!", "voce": "BORA!"}]
    shutil.copytree(cap, cap.with_name("cap002")); assert len(memoria.correcoes(cap.with_name("cap002") / "work")) == 1
    cli.post(f"{BASE}/historico/desfazer"); cli.post(f"{BASE}/historico/desfazer"); cli.post(f"{BASE}/historico/desfazer")
    assert memoria.correcoes(w)                                       # o capítulo 2 ainda tem a correção


# ------------------------------------------------------------------ termos
@pytest.mark.parametrize("ia,pessoa,orig,sai", [
    ("VÁ PARA A GUILDA!", "VÁ PARA O GRÊMIO!", "GO TO THE GUILD!", ("Guild", "Guilda", "Grêmio")),
    ("O REI DEMÔNIO VOLTOU", "O LORDE DAS TREVAS VOLTOU", "THE DEMON KING IS BACK", ("Demon King", "Rei Demônio", "Lorde das Trevas")),
    ("A Guilda caiu", "O Grêmio caiu", "The guild fell", ("Guild", "Guilda", "Grêmio")),
    ("VÁ PARA A GUILDA!", "CORRE PRA LÁ!", "GO TO THE GUILD!", None),              # frase nova, não troca de termo
    ("VÁ PARA A GUILDA!", "SIGA PARA A GUILDA!", "GO TO THE GUILD!", None),
    ("VÁ PARA A GUILDA!", "VÁ PARA O GRÊMIO!", "GO THERE!", None),                 # o termo não está no original
])
def test_percebe_troca_de_termo(ia, pessoa, orig, sai):
    s = memoria.sugerir(ia, pessoa, orig, GLOS); assert (s and (s["term"], s["de"], s["para"])) == sai


def test_troca_mantem_a_caixa_e_a_palavra_inteira():
    assert memoria.trocar("GUILDA, Guilda e guildado", "Guilda", "Grêmio") == "GRÊMIO, Grêmio e guildado"


def test_troca_termo_na_obra_toda(cli, cap):
    falas(cap, ("THE GUILD!", "A GUILDA!"), ("GUILDS ARE BAD", "GUILDA É RUIM"), ("HOME", "GUILDA"))
    cli.put(f"{BASE}/itens/001/1", json={"translation": "A GREMIO!"})
    s = cli.get(f"{BASE}/itens/001/1/termo").json(); assert s == {"term": "Guild", "de": "Guilda", "para": "Gremio"} and cli.get(f"{BASE}/itens/002/1/termo").json() is None
    ver = cli.post(f"{OBRA}/glossario/termo", json=s).json()["textos"]; assert [(m["pagina"], m["depois"]) for m in ver] == [("002", "GREMIO É RUIM")]     # a 001 já mudou; a 003 não tem o termo
    assert cli.get(OBRA).json()["glossario"][0]["pt"] == "Guilda"                                     # ver não muda nada
    r = cli.post(f"{OBRA}/glossario/termo", json={**s, "aplicar": True, "textos": [["cap001", "002", 1]]}).json()
    assert r["glossario"][0] == {"term": "Guild", "pt": "Gremio"} and esperar(cli, r["jobs"][0])["estado"] == "concluído"
    ed = revisao.ler(cap / "work")["itens"]; assert ed["002#1"]["translation"] == "GREMIO É RUIM" and "003#1" not in ed
    cli.post(f"{BASE}/historico/desfazer"); assert "002#1" not in revisao.ler(cap / "work")["itens"]
    n = cli.post(f"{OBRA}/glossario/termo", json={"term": "Sword", "para": "Espada", "aplicar": True}).json(); assert n["glossario"][-1] == {"term": "Sword", "pt": "Espada"} and n["jobs"] == []
    assert cli.post(f"{OBRA}/glossario/termo", json={"term": "Sword", "para": " "}).status_code == 400


def test_glossario_mudado_durante_a_traducao_nao_se_perde(tmp_path):
    f = tmp_path / "biblia.json"; antes = {"glossary": [{"term": "A", "pt": "1"}, {"term": "X", "pt": "9"}], "fonts": {}}
    depois = {"glossary": antes["glossary"] + [{"term": "B", "pt": "2"}], "fonts": {"dialogue": "Y.ttf"}}
    f.write_text(json.dumps(antes)); assert biblia.juntar(f, antes, depois) == depois
    f.write_text(json.dumps({"glossary": [{"term": "A", "pt": "um"}], "fonts": {}, "estilo": {"tratamento": "tu"}}))
    assert biblia.juntar(f, antes, depois) == {"glossary": [{"term": "A", "pt": "um"}, {"term": "B", "pt": "2"}], "fonts": {"dialogue": "Y.ttf"}, "estilo": {"tratamento": "tu"}}


# ------------------------------------------------------------------ custo
def test_preco_e_previsao(cli, cap, monkeypatch):
    assert custo.preco("claude-sonnet-5-5") == (2, 10) and custo.preco("claude-opus-5-20260101") == (5, 25) and custo.preco("outro") is None
    assert custo.usd((2, 10), 1_000_000, 100_000) == 3 and custo.usd(None, 1, 1) is None
    est = lambda prov, *c: cli.post(f"{OBRA}/estimar", json={"capitulos": list(c or ["cap001"]), "provedor": prov}).json()
    from conftest import responder_tudo
    responder_tudo(cap); assert est("anthropic")["paginas"] == 0                                                          # já respondido: não gasta de novo
    novo = cap.with_name("cap002"); (novo / "input").mkdir(parents=True); [shutil.copy(cap / "input" / "001.png", novo / "input" / f"{k:03d}.png") for k in (1, 2)]
    e = est("anthropic", "cap001", "cap002"); assert e["paginas"] == 2 and e["tipo"] == "api" and 0 < e["usd"] < .1 and not e["medido"]
    assert [est(p, "cap002")["tipo"] for p in ("codex", "claude-code", "gemini", "local", "manual")] == ["plano", "plano", "chave", "local", "manual"]
    monkeypatch.setattr(custo, "_openrouter", lambda: {}); assert est("openrouter", "cap002")["usd"] is None      # preço desconhecido não vira chute
    (cap / "output").mkdir(exist_ok=True); (cap / "output" / "metricas.json").write_text(json.dumps({"paginas": 4, "ia": {"usd_total": 2.0, "modelos_total": [llm.ANTHROPIC_MODEL], "blocos_pendentes": 0}}))
    e = est("anthropic", "cap002"); assert e["medido"] and e["usd"] == 1.0
    assert cli.post(f"{OBRA}/estimar", json={"capitulos": ["cap009"], "provedor": "x"}).status_code == 404


def test_custo_do_cache_entra_so_no_total():
    llm.reset_stats(); llm._uso(10, 5, "m", usd=.5); u = llm.STATS["last"]; llm.reset_stats(); llm._from_cache({"_uso": u}); llm._from_cache({"_uso": {"in": 1, "out": 1}})
    assert llm.STATS["usd"] == 0 and llm.STATS["usd_total"] == .5 and llm.STATS["modelos_total"] == ["m"]; llm.reset_stats()


def test_fila_soma_o_custo_e_abre_tarefa_antiga(isolado):
    from kuroko import fila, metrics
    j = fila.Job("O", "O", ["cap001", "cap002"], "anthropic", True)
    for l in ("│ IA: 6 pedidos agora · custou US$ 0.0312", "nada", "│ IA: 1 pedido agora · custou US$ 0.0100"):
        j._linha(l)
    assert j.info()["usd"] == pytest.approx(.0412); d = j.dados(); assert fila.Job.de_disco(d).usd == pytest.approx(.0412)
    d.pop("usd"); assert fila.Job.de_disco(d).usd == 0 and "custou US$" in open(metrics.__file__, encoding="utf-8").read()


def test_pagina_respondida_pela_metade_ainda_conta_no_custo(tmp_path):
    from kuroko import custo
    from conftest import pagina_falsa, responder_tudo
    c = pagina_falsa(tmp_path); assert custo.sem_resposta(c) == 1                                  # o item 2 ficou sem resposta
    responder_tudo(c); assert custo.sem_resposta(c) == 0
