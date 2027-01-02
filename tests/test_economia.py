"""A IA só recebe o que o programa não resolve sozinho, quase nunca imagem, e devolve só o que mudou."""
import json
import pytest
from PIL import Image, ImageDraw
from kuroko import custo, economia as ec, llm, mcp


def _it(i, ocr, conf=.9, flags=(), kind="text_bubble", box=(20, 20, 220, 120)):
    return {"id": i, "ocr": ocr, "ocr_conf": conf, "flags": list(flags), "kind": kind, "box": list(box), "bubble": None}


def _sinais(texto):
    im = Image.new("RGB", (200, 100), "white"); d = ImageDraw.Draw(im)
    for k, c in enumerate(texto):
        x = 30 + 24 * k; d.ellipse([x, 70, x + 9, 79], fill="black")
        if c == "!":
            d.polygon([(x - 1, 20), (x + 10, 20), (x + 7, 62), (x + 2, 62)], fill="black")
    return im


def test_pontuacao_lida_sem_ia():
    for lido, certo in (("…", "..."), ("？！", "?!"), ("000", "..."), ("…!!!", "...!!!"), (". . .", "..."), ("!", "!")):
        assert ec.so_sinais(lido) == certo
    for texto in ("OH...", "100", "", "-", "A!"):
        assert ec.so_sinais(texto) is None
    for s in ("...", "!", "...!", "!!"):
        assert ec.sinais_na_imagem(_sinais(s)) == s
    im = Image.new("RGB", (200, 100), "white"); ImageDraw.Draw(im).text((60, 30), "HUH?", fill="black", font_size=40); assert ec.sinais_na_imagem(im) is None


def test_resposta_enxuta_vira_completa_e_a_antiga_passa():
    out = {"items": [{"ref": "[001#1]", "t": "OI"}, {"ref": "001#2", "t": "BAM"}], "fora": ["001#3"], "sfx": ["001#2"], "ocr": [{"ref": "001#1", "t": "HI"}],
           "curtas": [], "duvidas": [{"ref": "001#1", "ver": "cena", "nota": "quem fala?"}], "glossary": [], "chapter_summary": "x"}
    a, b, c = ec.expandir(out, {"001#1": "H1", "001#2": "BOOM", "001#3": "LOGO"})["items"]
    assert (a["page"], a["id"], a["ocr_fixed"], a["needs_image"], a["note"]) == ("001", 1, "HI", True, "quem fala?") and a["confidence"] < .6
    assert b["is_sfx"] and b["ocr_fixed"] == "BOOM" and not b["needs_image"] and b["confidence"] > .9 and (c["action"], c["translation"]) == ("keep", "")
    velha = {"items": [{"page": "001", "id": 1}]}; assert ec.expandir(velha, {}) is velha


@pytest.fixture
def pedidos(monkeypatch):
    visto = []

    def ia(content, provider, escalate=False):
        import re
        visto.append({"texto": "\n".join(b["text"] for b in content if b["type"] == "text"), "imagens": sum(b["type"] == "image" for b in content), "escalate": escalate})
        refs = re.findall(r"^\[(\w+#\d+)\]", visto[-1]["texto"], re.M)
        return {**{k: [] for k in ("fora", "sfx", "ocr", "curtas", "duvidas", "glossary")}, "chapter_summary": "", "items": [{"ref": r, "t": f"FALA {r[-1]}"} for r in refs]}
    monkeypatch.setattr(llm, "call_llm", ia); monkeypatch.setattr(llm, "ocr_alt", lambda c: "2ND READING"); llm.reset_stats(); return visto


def _pags():
    return [{"page": "001", "size": [1000, 1400], "items": [_it(1, "HELLO THERE"), _it(2, "...", .5, ["confianca_baixa"]), _it(3, "", 0, ["vazio"]), _it(4, "", 0, ["vazio"], "text_free"),
                                                            _it(5, "出胡消防", .7, ["muitos_simbolos"], "text_free"), _it(6, "A GROUPOFX GOURMETZ", .8, ["palavra_desconhecida"])]}]


def test_so_vai_imagem_do_que_nao_deu_para_ler(pedidos, tmp_path, monkeypatch):
    im = {"001": Image.new("RGB", (1000, 1400), "white")}; monkeypatch.setattr(llm, "ocr_alt", lambda c: "")
    r = {i["id"]: i for i in llm.review_translate(_pags(), {}, tmp_path, "x", im)["items"]}; p = pedidos[0]
    assert len(pedidos) == 1 and p["imagens"] == 1 and "Recorte de [001#3]" in p["texto"] and len(r) == 6
    assert r[2]["translation"] == "..." and r[4]["action"] == r[5]["action"] == "keep" and r[6]["translation"] == "FALA 6" and llm.STATS["de_graca"] == 3
    assert "[001#2]" not in p["texto"] and "[001#5]" not in p["texto"]
    llm.review_translate(_pags(), {}, tmp_path, "x", im); assert len(pedidos) == 1                     # já respondido: nada é pedido de novo


def test_opcao_nunca_manda_imagem(pedidos, tmp_path, monkeypatch):
    monkeypatch.setenv("MANGA_IMAGENS", "nunca"); im = {"001": Image.new("RGB", (1000, 1400), "white")}
    llm.review_translate(_pags(), {}, tmp_path, "x", im); assert pedidos[0]["imagens"] == 0 and "2ª leitura: 2ND READING" in pedidos[0]["texto"]
    duv = {"page": "001", "id": 1, "ocr_fixed": "HI", "translation": "OI", "confidence": .5, "needs_image": True, "note": "quem fala?"}
    assert llm.escalate_with_crops([duv], im, _pags(), {}, tmp_path, "x")["items"] == [] and len(pedidos) == 1


def test_palavra_que_sobrou_se_corrige_sem_imagem_nem_modelo_caro(pedidos, tmp_path):
    im = {"001": Image.new("RGB", (1000, 1400), "white")}
    lint = {"page": "001", "id": 1, "ocr_fixed": "THE END", "translation": "THE FIM", "confidence": .5, "needs_image": False, "note": "lint: inglês na tradução: THE"}
    r = llm.escalate_with_crops([lint], im, _pags(), {}, tmp_path, "x")["items"]
    assert pedidos[0]["imagens"] == 0 and not pedidos[0]["escalate"] and "lint: inglês" in pedidos[0]["texto"] and r[0]["ocr_fixed"] == "THE END"
    llm.escalate_with_crops([dict(lint, id=6, note="", needs_image=True)], im, _pags(), {}, tmp_path, "x"); assert pedidos[1]["imagens"] == 1 and pedidos[1]["escalate"]


def test_balao_apertado_avisa_quanto_cabe():
    aperto = _it(1, "I CAN'T BELIEVE YOU ACTUALLY DID THAT TO HIM", box=(0, 0, 90, 90)); folga = dict(_it(2, "HEY YOU", box=(300, 300, 420, 340)), bubble=[200, 200, 600, 500])
    assert 4 <= ec.cabe(aperto, [aperto], 1000) < 60 and ec.cabe(folga, [folga], 1000) is None
    t = llm.chapter_payload([{"page": "001", "items": [aperto, folga]}], {}, larguras={"001": 1000}); assert "[001#1] (cabe " in t and "[001#2] HEY YOU" in t


def test_glossario_grande_manda_so_o_que_aparece():
    g = [{"term": f"Nome {k}", "pt": f"N{k}"} for k in range(60)]; pg = [{"page": "001", "items": [_it(1, "NOME7 IS HERE")]}]
    assert [x["term"] for x in ec.glossario_util(g, pg)] == ["Nome 7"] and ec.glossario_util(g[:5], pg) == g[:5]


def test_mcp_aceita_a_resposta_enxuta(isolado):
    from conftest import pagina_falsa
    c = pagina_falsa(isolado / "lib"); w = c / "work"; (w / "llm_bloco_001-001.json").unlink()
    (w / "pendente_001-001.json").write_text(json.dumps({"prompt": "[001#1] HELLO!", "arquivo_resposta": "llm_bloco_001-001.json", "schema": ec.SCHEMA}), encoding="utf-8")
    b = mcp.pendentes()["blocos"][0]["bloco"]; assert mcp.responder(b, {"items": [{"ref": "001#1", "t": "OLÁ!"}], "fora": ["001#2"]})["itens"] == 2
    a, k = json.loads((w / "llm_bloco_001-001.json").read_text(encoding="utf-8"))["items"]
    assert (a["translation"], a["ocr_fixed"], k["action"]) == ("OLÁ!", "HELLO!", "keep") and custo.sem_resposta(c) == 0


def test_palavra_partida_em_duas_caixas_nao_repete_letra():
    from kuroko.ocr import _unir
    cx = lambda x0, x1, y0=10, y1=47: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    assert _unir([(cx(9, 60), "YES", .7), (cx(42, 77), "S.", .6)]) == "YES."
    assert _unir([(cx(9, 60), "YES", .7), (cx(66, 120), "SIR", .6)]) == "YES SIR"                         # palavras vizinhas
    assert _unir([(cx(9, 60), "YES", .7), (cx(9, 60, 60, 97), "SIR", .6)]) == "YES SIR"                    # linha de baixo


def test_so_a_fala_esquecida_volta_para_a_ia():
    pgs = [{"page": "001", "items": [_it(1, "YES."), _it(2, "SUMIYAMA-SAN"), _it(3, "SLAM"), _it(4, "WAIT HERE"), _it(5, "NEWS", kind="text_free"), _it(6, "THE END"), _it(7, "Xqj Zvk"), _it(8, "THE ORDER")]}]
    fica = lambda i, **m: {"page": "001", "id": i, "ocr_fixed": "", "action": "keep", "is_sfx": False, **m}
    its = [fica(1), fica(2), fica(3, is_sfx=True), fica(5), fica(6, action="translate"), fica(7), fica(8)]     # o 4 ficou sem resposta
    assert [r["id"] for r in ec.esquecidos(pgs, its, ["The Order"])] == [1, 4]
    assert [r["id"] for r in ec.esquecidos(pgs, its, ["The Order"], {("001", 4): "ESPERE"})] == [1]           # já resolvido no editor


def test_balao_que_a_ia_deixou_no_original_e_pedido_de_novo(tmp_path, monkeypatch):
    """O capítulo inteiro: a IA joga "YES." fora, e o Kuroko pede de novo só ele, uma vez."""
    from kuroko.run import translate_chapter
    src = tmp_path / "input"; work = tmp_path / "work"; out = tmp_path / "output"; src.mkdir(); work.mkdir()
    im = Image.new("RGB", (600, 400), "gray"); d = ImageDraw.Draw(im)
    for x in (20, 310):
        d.ellipse([x, 60, x + 270, 300], fill="white", outline="black", width=3)
    d.text((110, 160), "YES.", fill="black", font_size=36); d.text((370, 160), "VERY WELL.", fill="black", font_size=28); im.save(src / "001.png")
    its = [{**_it(1, "YES.", box=(108, 160, 190, 200)), "bubble": [20, 60, 290, 300]}, {**_it(2, "VERY WELL.", box=(368, 160, 530, 195)), "bubble": [310, 60, 580, 300]}]
    for i in its:
        i.update(det_score=.9, segments=[{"text": i["ocr"], "conf": .9, "box": i["box"]}], refined=True)
    (work / "001.json").write_text(json.dumps({"page": "001", "size": [600, 400], "lang": "en", "items": its, "n_bubbles": 2, "sfx_checked": True}), encoding="utf-8"); pedidos = []

    def ia(content, provider, escalate=False):
        pedidos.append("\n".join(b.get("text", "") for b in content)); vazio = {k: [] for k in ("fora", "sfx", "ocr", "curtas", "duvidas", "glossary")}
        return {**vazio, "chapter_summary": "", **({"items": [{"ref": "001#2", "t": "MUITO BEM."}], "fora": ["001#1"]} if len(pedidos) == 1 else {"items": [{"ref": "001#1", "t": "SIM."}]})}
    monkeypatch.setattr(llm, "call_llm", ia)
    translate_chapter(src, work, out, "x", {}, skip_extract=True)
    tr = {t["id"]: t["translation"] for t in json.loads((work / "traducao.json").read_text(encoding="utf-8"))}
    assert tr == {1: "SIM.", 2: "MUITO BEM."} and len(pedidos) == 2 and "[001#1]" in pedidos[1] and "[001#2]" not in pedidos[1]
    translate_chapter(src, work, out, "x", {}, skip_extract=True); assert len(pedidos) == 2                  # não gasta de novo


def test_simbolo_no_meio_da_fala_pede_outra_leitura(monkeypatch):
    from kuroko import ocr
    assert ocr.quality_flags("△TOH ON!", .65) and not ocr.quality_flags("HOLD ON!", .65) and not ocr.quality_flags("I ♥ YOU", .9)
    assert ocr.reading_score("HOLD ON!") > ocr.reading_score("TOH INO")                                      # nome japonês vale menos que palavra do dicionário
    r = lambda t, c=.7: {"text": t, "conf": c, "flags": [], "segments": []}; pb = {}
    monkeypatch.setattr(ocr, "ocr_variant", lambda crop, offset, pad, f, pb_=False: pb["r"] if pb_ else r("TOH ON!"))
    for lido, certo in (("HOLD ON!", "HOLD ON!"), ("ON!", "TOH ON!"), ("", "TOH ON!")):
        pb["r"] = r(lido); assert ocr.ocr_best(None, first=r("△TOH ON!"))["text"].endswith(certo)
