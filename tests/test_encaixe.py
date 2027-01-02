"""O texto cabe no balão com quebras boas, e uma correção feita à mão não leva o capítulo de volta à IA."""
import json, os
import pytest
from PIL import Image, ImageDraw
from test_andamento import _cap
from test_app import cli  # noqa: F401
from test_base_v1 import _esperar, fila  # noqa: F401
from kuroko import custo, quebra, render, revisao

FONTE = "ComicNeue-Bold.ttf"; EST = {"fill": "black", "stroke": "white", "outlined": False}


def _sep(w, lang="pt-br"):
    k = [0, *quebra.silabas(w, lang), len(w)]; return "-".join(w[a:b] for a, b in zip(k, k[1:]))


def test_silabas():
    for w in "trans-por-te pers-pec-ti-va obs-truir car-ro nas-cer com-pa-nhei-ro psi-co-lo-gia ES-TRA-TÉ-GIA não ideia saí-da rit-mo".split():
        assert _sep(w.replace("-", "")) == w
    assert _sep("calle", "es") == "ca-lle" and _sep("through", "en") == "through"


def _balao(w, h, texto, curta="", **forma):
    img = Image.new("RGB", (w + 40, h + 40), "gray"); ImageDraw.Draw(img).ellipse([20, 20, 20 + w, 20 + h], fill="white", outline="black", width=3)
    it = {"id": 1, "kind": "text_bubble", "box": [20 + w // 6, 20 + h // 4, 20 + w * 5 // 6, 20 + h * 3 // 4], "bubble": [20, 20, 20 + w, 20 + h], "ocr": "HELLO THERE",
          "segments": [{"text": "HELLO", "box": [20 + w // 6, 20 + h // 4, 20 + w * 5 // 6, 20 + h // 4 + 34], "conf": .9}]}
    return img, render.typeset(img, it, texto, curta or texto, FONTE, EST, forma=forma)


def test_quebra_da_pessoa_vale_e_nada_fica_pendurado():
    f = render.Fonte(str(render.FONTS / FONTE), 30); larg = f.largura("DESCULPA A ") + 4
    assert quebra.quebrar("DESCULPA A DEMORA.", f, larg) == ["DESCULPA", "A DEMORA."]
    for forma in ({}, {"tamanho": 16}, {"quadro": [60, 60, 300, 250]}):
        _, i = _balao(300, 260, "NÃO\nPODE SER\nVERDADE", **forma); assert [l[0] for l in i["linhas"]] == ["NÃO", "PODE SER", "VERDADE"] and i["fit"]


def test_palavra_comprida_em_balao_estreito_separa_em_vez_de_sumir():
    _, i = _balao(74, 260, "EXTRAORDINARIAMENTE"); ls = [l[0] for l in i["linhas"]]
    assert i["fit"] and len(ls) == 2 and ls[0].endswith("-") and "".join(ls).replace("-", "") == "EXTRAORDINARIAMENTE"
    _, i = _balao(260, 200, "ESPERA!"); assert [l[0] for l in i["linhas"]] == ["ESPERA!"]           # cabe: nunca separa
    img, i = _balao(40, 34, "UM TEXTO QUE NÃO CABE AQUI DE JEITO NENHUM MESMO"); assert not i["fit"] and i["linhas"]      # aparece, e fica marcado



def _rodar(fila, tipo, **k):      # noqa: F811
    j = fila.Job("Obra Teste", "Obra Teste", ["cap001"], "claude-code", True, tipo=tipo, **k); fila.enfileirar(j); _esperar(j, ["erro", "concluído"]); return j


def test_gerar_com_as_edicoes_nao_chama_a_ia(fila, monkeypatch):      # noqa: F811
    """A IA está fora do ar: o que a pessoa escreveu basta."""
    monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); c = _cap(); w = c / "work"; ids = [i["id"] for i in json.loads((w / "001.json").read_text(encoding="utf-8"))["items"]]
    for f in w.glob("llm_*"):
        f.unlink()
    for i in ids:
        revisao.editar(w, "001", i, {"translation": f"FEITO À MÃO {i}"})
    assert custo.sem_resposta(c) == 0
    for tipo in ("redesenhar", "traduzir"):
        j = _rodar(fila, tipo); assert j.estado == "concluído" and not j.aviso and not any("PENDENTE" in l for l in j.log), j.log
    assert {t["translation"] for t in json.loads((w / "traducao.json").read_text(encoding="utf-8"))} == {f"FEITO À MÃO {i}" for i in ids} and list(c.parents[1].glob("*.cbz"))
    assert any("1 página(s) sem mudança" in l for l in j.log)                # a 2ª vez aproveita o desenho
    antes = (c / "output" / "001.png").read_bytes(); revisao.editar(w, "001", ids[0], {"translation": "OUTRA COISA"}); j = _rodar(fila, "redesenhar")
    assert not any("sem mudança" in l for l in j.log) and (c / "output" / "001.png").read_bytes() != antes


def test_desenho_de_versao_antiga_e_refeito_sem_ia(fila, monkeypatch):      # noqa: F811
    """Depois de atualizar o programa, "Redesenhar sem IA" aplica o encaixe novo e mantém o que a pessoa escreveu."""
    from kuroko import desenho
    monkeypatch.setenv("MANGA_CLAUDE_BIN", "/nao/existe/claude"); c = _cap(); w = c / "work"; revisao.editar(w, "001", 1, {"translation": "FEITO À MÃO"})
    j = _rodar(fila, "redesenhar"); assert j.estado == "concluído", j.log
    d = json.loads((w / "desenho.json").read_text(encoding="utf-8")); novo = d["001"][0]; d["001"][0] = "assinatura da versão antiga"; (w / "desenho.json").write_text(json.dumps(d), encoding="utf-8")
    j = _rodar(fila, "redesenhar"); assert j.estado == "concluído" and not any("sem mudança" in l for l in j.log), j.log
    assert json.loads((w / "desenho.json").read_text(encoding="utf-8"))["001"][0] == novo and desenho.VERSAO >= 2
    assert "FEITO À MÃO" in (w / "traducao.json").read_text(encoding="utf-8")


def test_redesenhar_no_editor_ja_deixa_a_pagina_pronta(cli, monkeypatch):      # noqa: F811
    """A página que o editor acabou de redesenhar não é desenhada outra vez ao gerar os arquivos, e o relatório dela fica."""
    from kuroko import fila as f
    try:
        c = _cap(); base = "/api/obras/Obra Teste/cap/cap001"; iniciar = lambda: cli.post(f"{base}/renderizar", json={}).json()["id"]
        _esperar(f.JOBS[iniciar()], ["concluído"]); rel = json.loads((c / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"]
        cli.put(f"{base}/itens/001/1", json={"translation": "MUDEI\nAQUI"}); r = cli.post(f"{base}/paginas/001/desenhar"); assert r.status_code == 200 and not r.json().get("job")
        j = f.JOBS[iniciar()]; _esperar(j, ["concluído"]); assert any("1 página(s) sem mudança" in l for l in j.log), j.log
        novo = json.loads((c / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"]; assert len(novo) == len(rel)
        ex = cli.get(f"{base}/exportar").json(); assert ex["arquivos"] and not any(a["desatualizado"] for a in ex["arquivos"])
    finally:
        f.OPERARIO.desligar(); f.ESTUDIO.desligar()


def test_so_pede_a_ia_o_que_a_pessoa_nao_fez(tmp_path, monkeypatch):
    from kuroko import llm
    pags = [{"page": "001", "items": [{"id": i, "ocr": t, "ocr_conf": .9, "kind": "text_bubble", "flags": [], "box": [0, 0, 9, 9]} for i, t in ((1, "HELLO"), (2, "GOODBYE"))]}]; visto = []

    def ia(content, provider, **k):
        visto.append(content[0]["text"])
        return {"items": [{"page": "001", "id": 2, "ocr_fixed": "GOODBYE", "action": "translate", "translation": "TCHAU", "short": "TCHAU", "confidence": .9, "needs_image": False, "note": "", "is_sfx": False}], "glossary": [], "chapter_summary": ""}
    monkeypatch.setattr(llm, "call_llm", ia)
    for _ in range(2):
        r = llm.review_translate(pags, {}, tmp_path, "anthropic", {}, True, {("001", 1): "OLÁ"}); assert [i["id"] for i in r["items"]] == [2]
    assert len(visto) == 1 and "HELLO => OLÁ" in visto[0] and visto[0].count("HELLO") == 1


def _original(linhas, alto):
    """Página com um balão e o texto original em linhas de altura conhecida."""
    img = Image.new("RGB", (1200, 1700), "white"); d = ImageDraw.Draw(img); d.ellipse([300, 300, 760, 700], outline="black", width=4)
    f = render.Fonte(str(render.FONTS / FONTE), round(alto / render.cap_ratio(str(render.FONTS / FONTE)))); segs = []
    for k, t in enumerate(linhas):
        w = f.largura(t); x, y = 530 - w / 2, 430 + k * 34; render._riscar(img, f, [(t, x, y)], "black", 0, "white")
        b = f.caixa(t, x, y); segs.append({"text": t, "conf": .9, "box": [int(b[0]), int(b[1]), int(b[2]) + 1, int(b[3]) + 1]})
    cx = [min(s["box"][0] for s in segs) - 6, min(s["box"][1] for s in segs) - 6, max(s["box"][2] for s in segs) + 6, max(s["box"][3] for s in segs) + 6]
    return img, {"id": 1, "kind": "text_bubble", "box": cx, "bubble": [300, 300, 760, 700], "ocr": " ".join(linhas), "segments": segs}


def test_letra_do_tamanho_da_original_e_nao_da_caixa_do_leitor():
    img, it = _original(["THE CRIMINAL", "ORGANIZATION"], 18); h = render.altura_da_letra(img, it)
    assert abs(h - 18) <= 1.5
    for folga in (-3, 5):                     # a caixa do leitor varia; o tamanho final, não
        for s in it["segments"]:
            s["box"][3] = s["box"][1] + 18 + folga
        r = render.typeset(Image.new("RGB", img.size, "white"), {**it, "bubble": [300, 300, 760, 700]}, "A ORGANIZAÇÃO CRIMINOSA", "", FONTE, EST, letra=h)
        assert abs(r["size"] * render.cap_ratio(str(render.FONTS / FONTE)) - 18) <= 1.5
    assert render.altura_da_letra(Image.new("RGB", img.size, "white"), it) is None and render.altura_da_letra(img, {**it, "kind": "text_free"}) is None


def test_reticencias_estreitas_so_com_fala():
    assert render._tres_pontos(str(render.FONTS / "ComicRelief-Bold.ttf"))
    img, it = _original(["I SEE..."], 18); liso = lambda t: render.typeset(Image.new("RGB", img.size, "white"), it, t, "", "ComicRelief-Bold.ttf", EST)
    r = liso("ENTENDO..."); assert r["linhas"][0][0] == "ENTENDO…" and r["used"] == "ENTENDO..."       # o texto da pessoa não muda
    assert liso("...")["linhas"][0][0] == "..."
