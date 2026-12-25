"""Editor completo: caixas, posição do texto, pincel, desfazer, páginas e obras. Sem modelos de IA nem OCR."""
import io, json, time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from conftest import pagina_falsa

from kuroko import desenho, edicao, limpa, paginas, revisao

BASE = "/api/obras/Obra Teste/cap/cap001"


@pytest.fixture
def cli(isolado):
    from kuroko import fila
    from kuroko.app import app
    yield TestClient(app, base_url="http://127.0.0.1")
    fila.ESTUDIO.desligar()


@pytest.fixture
def cap(isolado):
    c = pagina_falsa(Path(isolado) / "lib"); im = Image.new("RGB", (400, 600), "white"); d = ImageDraw.Draw(im)
    d.ellipse([5, 5, 210, 90], outline="black", width=2); d.rectangle([60, 40, 150, 54], fill="black"); im.save(c / "input" / "001.png")
    r = json.loads((c / "work" / "llm_bloco_001-001.json").read_text(encoding="utf-8"))["items"]
    (c / "work" / "respostas.json").write_text(json.dumps([dict(x, lint=[]) for x in r]))
    (c.parents[1] / "biblia.json").write_text(json.dumps({"series": "Obra Teste", "fonts": {"dialogue": "ComicNeue-Bold.ttf", "caption": "LeagueGothic.ttf"}}))
    return c


def novas_paginas(c, n):
    """Páginas 002..n, cada uma de uma cor, com um texto e tradução próprios."""
    its = json.loads((c / "work" / "respostas.json").read_text(encoding="utf-8"))
    for k in range(2, n + 1):
        pg = f"{k:03d}"; Image.new("RGB", (400, 600), (k * 20, 100, 100)).save(c / "input" / f"{pg}.png")
        d = json.loads((c / "work" / "001.json").read_text(encoding="utf-8")); d["page"] = pg; d["items"][0]["ocr"] = f"P{k}"
        (c / "work" / f"{pg}.json").write_text(json.dumps(d)); its.append(dict(its[0], page=pg, translation=f"T{k}"))
        (c / "work" / f"llm_bloco_{pg}-{pg}.json").write_text(json.dumps({"items": [its[-1]]}))
    (c / "work" / "respostas.json").write_text(json.dumps(its)); (c / "work" / "traducao.json").write_text(json.dumps(its))


def foto(c, pg="001"):
    return np.asarray(Image.open(c / "output" / f"{pg}.png").convert("RGB")).astype(int)


def tinta(a):
    """Caixa do que está escuro."""
    ys, xs = np.nonzero(a.min(axis=2) < 128)
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


# ------------------------------------------------------------------ desfazer
def test_desfazer_volta_a_ia_e_sobrevive_a_fechar(tmp_path):
    revisao.editar(tmp_path, "001", 1, {"translation": "A"}); revisao.editar(tmp_path, "001", 2, {"font": "X.ttf"})
    assert revisao.pode(tmp_path) == ("fonte", None)
    revisao.desfazer(tmp_path); r = revisao.desfazer(tmp_path)
    assert r["pagina"] == "001" and r["desenho"] and revisao.ler(tmp_path)["itens"] == {} and revisao.desfazer(tmp_path) is None
    revisao.refazer(tmp_path); assert revisao.ler(tmp_path)["itens"] == {"001#1": {"translation": "A"}}
    revisao.editar(tmp_path, "001", 1, {"tamanho": 20})             # mudança nova descarta o que estava para refazer
    assert revisao.pode(tmp_path) == ("tamanho da letra", None)


def test_digitacao_seguida_e_um_passo_so(tmp_path, monkeypatch):
    for t in ("O", "OL", "OLÁ"):
        revisao.editar(tmp_path, "001", 1, {"translation": t})
    revisao.desfazer(tmp_path); assert revisao.ler(tmp_path)["itens"] == {}
    revisao.refazer(tmp_path); assert revisao.ler(tmp_path)["itens"]["001#1"]["translation"] == "OLÁ"
    agora = time.time(); monkeypatch.setattr(revisao.time, "time", lambda: agora + 60)
    revisao.editar(tmp_path, "001", 1, {"translation": "OI"}); revisao.desfazer(tmp_path)
    assert revisao.ler(tmp_path)["itens"]["001#1"]["translation"] == "OLÁ"


def test_desfazer_guarda_comentarios(tmp_path):
    revisao.editar(tmp_path, "001", 1, {"translation": "A"}); revisao.editar(tmp_path, "001", 1, {"comentario": "ok"})
    revisao.desfazer(tmp_path); it = revisao.ler(tmp_path)["itens"]["001#1"]
    assert "translation" not in it and it["comentarios"][0]["texto"] == "ok"


# ------------------------------------------------------------------ caixas
def _work(tmp_path, itens):
    (tmp_path / "001.json").write_text(json.dumps({"page": "001", "size": [400, 600], "items": itens})); return tmp_path


def it(i, box, ocr="A", **k):
    return {"id": i, "kind": "text_bubble", "box": box, "bubble": None, "ocr": ocr, "ocr_conf": .9, "flags": [], "segments": [], **k}


def test_caixa_nova_entra_na_ordem_de_leitura(tmp_path):
    w = _work(tmp_path, [it(1, [300, 10, 380, 60]), it(2, [10, 10, 90, 60]), it(3, [10, 400, 90, 460])])
    n = edicao.criar(w, "001", [220, 12, 150, 55], (400, 600))
    assert n == 1001 and edicao.rotulo(n) == "+1"
    assert [i["id"] for i in edicao.pagina(w, "001", direita=True)["items"]] == [1, n, 2, 3]
    edicao.apagar(w, "001", [n, 2]); assert [i["id"] for i in edicao.pagina(w, "001")["items"]] == [1, 3]
    assert edicao.criar(w, "001", [0, 0, 50, 50], (400, 600)) == 1002                    # número de caixa apagada não volta
    with pytest.raises(ValueError):
        edicao.criar(w, "001", [5, 5, 7, 300], (400, 600))


def test_leitura_do_ocr_nao_vira_outro_passo(tmp_path):
    w = _work(tmp_path, []); n = edicao.criar(w, "001", [10, 10, 90, 90], (400, 600))
    edicao.gravar_leitura(w, "001", n, {"ocr": "HEY"}); assert edicao.pagina(w, "001")["items"][0]["ocr"] == "HEY"
    revisao.desfazer(w); assert edicao.pagina(w, "001")["items"] == [] and revisao.pode(w)[0] is None
    edicao.gravar_leitura(w, "001", n, {"ocr": "TARDE"}); assert edicao.pagina(w, "001")["items"] == []     # desfeita enquanto lia
    revisao.refazer(w); assert edicao.pagina(w, "001")["items"][0]["ocr"] == "HEY"


def test_juntar_e_dividir(tmp_path):
    b = [0, 0, 200, 200]
    seg = lambda t, y: {"text": t, "box": [20, y, 150, y + 20], "conf": .9}
    w = _work(tmp_path, [it(1, [20, 100, 150, 120], "TWO", bubble=b, segments=[seg("TWO", 100)]), it(2, [20, 20, 150, 40], "ONE", bubble=b, segments=[seg("ONE", 20)])])
    trad = {1: {"translation": "DOIS!", "short": "2"}, 2: {"translation": "UM.", "short": ""}}
    n = edicao.juntar(w, "001", [1, 2], trad); p = edicao.pagina(w, "001")["items"]
    assert [i["id"] for i in p] == [n] and p[0]["ocr"] == "ONE TWO" and p[0]["box"] == [20, 20, 150, 120]
    assert revisao.ler(w)["itens"][f"001#{n}"]["translation"] == "UM. DOIS!"
    a, c = edicao.dividir(w, "001", n, {}); p = {i["id"]: i for i in edicao.pagina(w, "001")["items"]}; ed = revisao.ler(w)["itens"]
    assert list(p) == [a, c] and (p[a]["ocr"], p[c]["ocr"]) == ("ONE", "TWO") and p[a]["box"][3] == p[c]["box"][1] == 70
    assert (ed[f"001#{a}"]["translation"], ed[f"001#{c}"]["translation"]) == ("UM.", "DOIS!")
    revisao.desfazer(w); revisao.desfazer(w); assert [i["id"] for i in edicao.pagina(w, "001")["items"]] == [1, 2]
    with pytest.raises(ValueError):
        edicao.juntar(w, "001", [1, 1], trad)
    with pytest.raises(ValueError):
        edicao.apagar(w, "001", [77])


# ------------------------------------------------------------------ desenho
def test_mover_girar_e_mudar_tamanho(cap):
    bib = json.loads((cap.parents[1] / "biblia.json").read_text(encoding="utf-8")); w = cap / "work"

    def fazer(**m):
        if m:
            revisao.editar(w, "001", 1, m)
        assert desenho.atualizar(cap, "001", bib)
        r = next(r for r in json.loads((cap / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"] if r.get("id") == 1)
        return foto(cap), r
    a, r0 = fazer(); assert r0["used"] == "OLÁ!" and r0["estilo"] == "texto" and r0["fit"]
    b, r1 = fazer(desl=[60, 200])                       # o mesmo desenho, em outro lugar
    x0, y0, x1, y1 = r0["rect"]; assert r1["rect"] == [x0 + 60, y0 + 200, x1 + 60, y1 + 200] and r1["size"] == r0["size"]
    assert np.array_equal(a[y0:y1, x0:x1], b[y0 + 200:y1 + 200, x0 + 60:x1 + 60]) and (b[y0 + 4:y1 - 4, x0:x1] > 200).all()
    c, r2 = fazer(desl=None, quadro=[100, 300, 300, 500]); assert r2["size"] > 1.5 * r0["size"] and r2["moldura"] == [100, 300, 300, 500]
    t = tinta(c[95:]); assert t[0] >= 100 and t[2] <= 300 and t[1] + 95 >= 300 and t[3] + 95 <= 500
    d, r3 = fazer(tamanho=20); e, r4 = fazer(giro=90); assert r3["size"] == 20
    lar = lambda q: (q[2] - q[0], q[3] - q[1]); d1, e1 = lar(tinta(d[95:])), lar(tinta(e[95:]))
    assert abs(d1[0] - e1[1]) <= 2 and abs(d1[1] - e1[0]) <= 2                    # girou 90 graus
    assert abs(lar(r4["rect"])[0] - lar(r3["rect"])[1]) <= 3
    f, r5 = fazer(giro=None, cor="#ff0000", borda="#0000ff"); assert ((f[95:, :, 0] > 200) & (f[95:, :, 1] < 60)).any() and ((f[95:, :, 2] > 200) & (f[95:, :, 0] < 60)).any()
    g, r6 = fazer(borda="sem", tamanho=200); assert r6["contorno"] == 0 and r6["fit"] is False and r6["review"]        # avisa que passou da moldura
    while revisao.desfazer(w):
        pass
    assert np.array_equal(fazer()[0], a)


def test_caixa_sem_texto_embaixo_nao_apaga_a_arte(cap):
    im = Image.open(cap / "input" / "001.png").convert("RGB"); ImageDraw.Draw(im).line([200, 400, 390, 590], fill="black", width=9); im.save(cap / "input" / "001.png")
    w = cap / "work"; n = edicao.criar(w, "001", [210, 410, 380, 580], im.size); revisao.editar(w, "001", n, {"translation": "nota"})
    desenho.atualizar(cap, "001", {}); r = next(r for r in json.loads((cap / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"] if r.get("id") == n)
    assert r["clean"] == "nenhuma" and (np.asarray(Image.open(w / "limpa" / "001.png").convert("RGB"))[400:] == np.asarray(im)[400:]).all()


def test_maiusculas_so_no_texto_escolhido(cap):
    revisao.editar(cap / "work", "001", 1, {"translation": "Olá, você", "caixa": "normal"}); desenho.atualizar(cap, "001", {})
    usado = lambda: next(r["used"] for r in json.loads((cap / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"] if r.get("id") == 1)
    assert usado() == "Olá, você"
    revisao.editar(cap / "work", "001", 1, {"caixa": None}); desenho.atualizar(cap, "001", {}); assert usado() == "OLÁ, VOCÊ"


def test_so_apagar_o_original(cap):
    revisao.editar(cap / "work", "001", 1, {"action": "limpar"}); desenho.atualizar(cap, "001", {})
    assert (foto(cap)[36:58, 55:155] > 200).all()


def test_capitulo_antigo_pede_redesenho_completo(cap):
    (cap / "work" / "respostas.json").unlink(); (cap / "work" / "traducao.json").write_text("[]")
    assert desenho.atualizar(cap, "001", {}) is False


# ------------------------------------------------------------------ pincel
def test_pincel_na_ordem_e_sem_refazer_o_que_ja_estava(tmp_path, monkeypatch):
    org = tmp_path / "001.png"; im = Image.new("RGB", (200, 200), "white"); ImageDraw.Draw(im).rectangle([50, 50, 90, 90], fill="black"); im.save(org)
    feitos = []; real = limpa.pincelar
    monkeypatch.setattr(limpa, "pincelar", lambda a, o, t: (feitos.append(t["modo"]), real(a, o, t))[1])

    def ver():
        return np.asarray(limpa.camada(tmp_path, org, im, [], edicao.tracos(revisao.ler(tmp_path), "001"))[0])
    p = lambda **k: edicao.pincelar(tmp_path, "001", k, im.size)
    p(modo="apagar", r=30, pts=[[70, 70]]); assert (ver() == 255).all()                          # em volta é liso: some com a cor do fundo
    p(modo="cor", r=5, pts=[[10, 10], [60, 10]], cor="#FF0000"); a = ver(); assert tuple(a[10, 35]) == (255, 0, 0) and tuple(a[70, 70]) == (255, 255, 255)
    p(modo="restaurar", r=8, pts=[[70, 70]]); a = ver(); assert tuple(a[70, 70]) == (0, 0, 0) and tuple(a[52, 52]) == (255, 255, 255)
    assert feitos == ["apagar", "cor", "restaurar"]                                              # cada traço aplicado uma vez só
    revisao.desfazer(tmp_path); assert tuple(ver()[70, 70]) == (255, 255, 255)
    edicao.limpar_pincel(tmp_path, "001"); assert (ver() == np.asarray(im)).all()
    for ruim in ({"modo": "x", "pts": [[1, 1]]}, {"modo": "cor", "pts": [[1, 1]], "cor": "red"}, {"modo": "apagar", "pts": []}):
        with pytest.raises(ValueError):
            p(**ruim)


# ------------------------------------------------------------------ páginas
def _estado(c):
    """{cor da página: o que está ligado a ela}"""
    w = c / "work"; trad = {t["page"]: t["translation"] for t in json.loads((w / "respostas.json").read_text(encoding="utf-8"))}; ed = revisao.ler(w)
    ia = {r["page"]: r["translation"] for f in w.glob("llm_bloco_*.json") for r in json.loads(f.read_text(encoding="utf-8"))["items"]}
    out = {}
    for p in paginas.nomes(c):
        d = json.loads((w / f"{p}.json").read_text(encoding="utf-8")) if (w / f"{p}.json").exists() else {}
        out[p] = (Image.open(c / "input" / f"{p}.png").getpixel((399, 599))[0], d.get("page"), (d.get("items") or [{}])[0].get("ocr"), trad.get(p), ia.get(p),
                  ed["itens"].get(f"{p}#1", {}).get("translation"), [q["texto"] for q in ed["qc"] if q["page"] == p])
    return out


def test_mudar_paginas_de_lugar(cap):
    novas_paginas(cap, 4); w = cap / "work"
    revisao.editar(w, "003", 1, {"translation": "EDITADO"}); revisao.alterar(w, lambda d: d["qc"].append({"id": 1, "page": "004", "texto": "qc4", "estado": "aberto"}))
    a = _estado(cap); paginas.arranjar(cap, ["003", "001", "004", "002"]); b = _estado(cap)
    sem_nome = lambda v: (v[0], *v[2:])
    assert [sem_nome(b[k]) for k in ("001", "002", "003", "004")] == [sem_nome(a[k]) for k in ("003", "001", "004", "002")]
    assert all(v[1] == k for k, v in b.items()) and b["001"][5] == "EDITADO" and b["003"][6] == ["qc4"]
    revisao.desfazer(w); assert _estado(cap)["001"][5] is None                      # o desfazer acompanha a página
    paginas.arranjar(cap, ["001", None, "004"], [Image.new("RGB", (400, 600), (7, 7, 7))]); c = _estado(cap)      # apaga duas e põe uma no meio
    assert sorted(c) == ["001", "002", "003"] and c["002"][0] == 7 and c["002"][1:6] == (None,) * 5 and c["003"][3] == "T2" and c["003"][4] == "T2"
    assert not list(cap.glob("apagadas~")) and not list((cap / "input").glob("~*"))
    for ruim in (["001", "001"], ["009"], []):
        with pytest.raises(ValueError):
            paginas.arranjar(cap, ruim)


def test_arquivo_em_uso_nao_deixa_paginas_pela_metade(cap, monkeypatch):
    novas_paginas(cap, 3); a = _estado(cap); real = paginas.os.replace; n = [0]

    def falha(de, para):
        n[0] += 1
        if n[0] == 5:
            raise PermissionError("em uso")
        real(de, para)
    monkeypatch.setattr(paginas.os, "replace", falha)
    with pytest.raises(ValueError, match="em uso"):
        paginas.arranjar(cap, ["003", "002", "001"])
    assert _estado(cap) == a


def test_trocar_a_imagem(cap):
    w = cap / "work"; revisao.editar(w, "001", 1, {"quadro": [100, 100, 200, 200], "tamanho": 20})
    edicao.pincelar(w, "001", {"modo": "apagar", "r": 10, "pts": [[50, 50]]}, (400, 600))
    paginas.trocar(cap, "001", Image.new("RGB", (800, 1200), "white"), True); p = edicao.pagina(w, "001"); d = revisao.ler(w)
    assert p["size"] == [800, 1200] and p["items"][0]["box"] == [20, 20, 400, 160] and p["items"][0]["bubble"] == [10, 10, 420, 180]
    assert d["itens"]["001#1"] == {"quadro": [200, 200, 400, 400], "tamanho": 40} and edicao.tracos(d, "001")[0] == {"modo": "apagar", "r": 20, "pts": [[100, 100]]}
    with pytest.raises(ValueError, match="proporção"):
        paginas.trocar(cap, "001", Image.new("RGB", (800, 800)), True)
    paginas.trocar(cap, "001", Image.new("RGB", (300, 300), "white"), False)
    assert edicao.pagina(w, "001")["items"] == [] and revisao.ler(w)["itens"] == {} and desenho.ler_respostas(w) == {}


# ------------------------------------------------------------------ IA
def test_pede_de_novo_so_o_que_a_ia_esqueceu(isolado, monkeypatch):
    """Bloco com 1 de 3 respostas: a IA esquece um dos dois que faltam; na vez seguinte só esse é pedido."""
    from kuroko import llm
    w = isolado; its = [{"id": i, "kind": "text_bubble", "box": [0, 0, 9, 9], "bubble": None, "ocr": f"T{i}", "ocr_conf": .9, "flags": [], "segments": []} for i in (1, 2, 3)]
    r = lambda i: {"page": "001", "id": i, "ocr_fixed": f"T{i}", "action": "translate", "translation": f"R{i}", "short": f"R{i}", "confidence": .9, "needs_image": False, "note": "", "is_sfx": False}
    (w / "llm_bloco_001-001.json").write_text(json.dumps({"items": [r(1)], "glossary": [], "chapter_summary": ""}))
    pedidos = []; responde = [[r(2)], [r(3)]]
    monkeypatch.setattr(llm, "call_llm", lambda c, p, escalate=False: (pedidos.append(c[0]["text"]), {"items": responde[len(pedidos) - 1], "glossary": [], "chapter_summary": ""})[1])
    rodar = lambda: sorted(x["translation"] for x in llm.review_translate([{"page": "001", "size": [9, 9], "items": its}], {}, w, "gemini")["items"])
    assert rodar() == ["R1", "R2"] and rodar() == ["R1", "R2", "R3"] == rodar()
    assert len(pedidos) == 2 and "T3" in pedidos[1] and "T2" not in pedidos[1]


def test_so_pede_a_ia_o_que_falta(cap, monkeypatch):
    from kuroko import llm
    novas_paginas(cap, 2); w = cap / "work"; paginas.arranjar(cap, ["002", "001"]); pedidos = []
    monkeypatch.setattr(llm, "call_llm", lambda c, p, escalate=False: (pedidos.append(c[0]["text"]), {"items": [], "glossary": [], "chapter_summary": ""})[1])
    pgs = [json.loads((w / f"{p}.json").read_text(encoding="utf-8")) for p in ("001", "002")]
    for p in pgs:
        p["items"] = p["items"][:1]
    r = llm.review_translate(pgs, {}, w, "codex", {}); assert not pedidos and {i["page"]: i["translation"] for i in r["items"]} == {"001": "T2", "002": "OLÁ!"}
    pgs[1]["items"].append(dict(it(9, [1, 1, 50, 50], "NEW")))
    llm.review_translate(pgs, {}, w, "codex", {}); assert len(pedidos) == 1 and "NEW" in pedidos[0] and "P2" not in pedidos[0].split("Itens em ordem")[1]


def test_traduzir_uma_caixa(cap, monkeypatch):
    from kuroko import llm
    w = cap / "work"; n = edicao.criar(w, "001", [10, 200, 150, 260], (400, 600)); pedidos = []
    monkeypatch.setattr(llm, "call_llm", lambda c, p, escalate=False: (pedidos.append(c[0]["text"]), {"items": [
        {"page": "001", "id": n, "ocr_fixed": "RUN", "action": "translate", "translation": "CORRE", "short": "", "confidence": .9, "needs_image": False, "note": "", "is_sfx": False}]})[1])
    ver = lambda: llm.traduzir_avulsos([edicao.pagina(w, "001")], revisao.ler(w), {}, w, "codex", {})
    assert ver() == [] and not pedidos
    revisao.editar(w, "001", n, {"ia": "RUN"}); assert ver()[0]["translation"] == ver()[0]["translation"] == "CORRE" and len(pedidos) == 1
    revisao.editar(w, "001", n, {"ia": "RUN!"}); ver(); assert len(pedidos) == 2                 # texto corrigido: pergunta de novo

    def cai(*a, **k):
        raise RuntimeError("fora do ar")
    monkeypatch.setattr(llm, "call_llm", cai); revisao.editar(w, "001", n, {"ia": "STOP"})
    with pytest.raises(SystemExit, match="fora do ar"):
        ver()


# ------------------------------------------------------------------ API
def test_api_do_editor(cli, cap):
    r = cli.put(f"{BASE}/itens/001/1", json={"desl": [30, 100], "giro": 10}).json()
    assert r["pagina"]["itens"][0]["editado"] == {"desl": [30, 100], "giro": 10.0} and r["desfazer"] == ["posição do texto", None]
    p = cli.post(f"{BASE}/paginas/001/desenhar").json()["pagina"]; i = p["itens"][0]
    assert p["traduzida"] and p["v"] and p["limpa"] and i["coube"] and i["moldura"][1] > 100
    assert cli.get(f"{BASE}/img/limpa/001.png").status_code == 200
    n = cli.post(f"{BASE}/caixas/001", json={"box": [10, 200, 100, 260]}).json(); assert n["pagina"]["itens"][-2]["rot"] == "+1"
    m = cli.post(f"{BASE}/caixas/001/juntar", json={"ids": [n["id"], 2]}).json(); assert [x["rot"] for x in m["pagina"]["itens"]] == ["1", "+2"]
    u = cli.post(f"{BASE}/historico/desfazer").json(); assert u["rotulo"] == "juntar caixas" and len(u["pagina"]["itens"]) == 3
    assert len(cli.post(f"{BASE}/historico/refazer").json()["pagina"]["itens"]) == 2
    assert cli.post(f"{BASE}/pincel/001", json={"modo": "cor", "r": 5, "pts": [[5, 5]], "cor": "#000000"}).json()["pagina"]["pincel"] == 1
    from kuroko.app import arquivo_limpo
    cli.post(f"{BASE}/paginas/001/desenhar"); assert arquivo_limpo(cap / "work", "001").name == "001.pincel.png"
    assert cli.delete(f"{BASE}/pincel/001").json()["pagina"]["pincel"] == 0
    cli.post(f"{BASE}/paginas/001/desenhar"); assert arquivo_limpo(cap / "work", "001").name == "001.png"      # a camada mostrada é a sem pincel
    assert cli.put(f"{BASE}/itens/001/1", json={"desl": [0, 0]}).json()["pagina"]["itens"][0]["editado"] == {"giro": 10.0}


@pytest.mark.parametrize("ruim", [{"quadro": [1, 2, 3]}, {"quadro": [0, 0, 1, 1]}, {"quadro": [900, 0, 990, 50]}, {"desl": "x"}, {"giro": "a"}, {"giro": float("1e9")},
                                  {"tamanho": 0}, {"cor": "red"}, {"borda": "url(x)"}, {"modo": "?"}, {"translation": 5}, {"action": ["keep"]}])
def test_api_recusa_valores_invalidos(cli, cap, ruim):
    assert cli.put(f"{BASE}/itens/001/1", json=ruim).status_code == 400 and not revisao.ler(cap / "work")["itens"]


def test_api_pagina_ou_caixa_que_nao_existe(cli, cap):
    assert cli.put(f"{BASE}/itens/001/99", json={"nota": "x"}).status_code == 404
    assert cli.put(f"{BASE}/itens/009/1", json={"nota": "x"}).status_code == 404
    assert cli.post(f"{BASE}/caixas/001/apagar", json={"ids": [99]}).status_code == 400
    assert cli.post(f"{BASE}/caixas/001/juntar", json={}).status_code == 400
    assert cli.post(f"{BASE}/caixas/001/explodir", json={"ids": [1]}).status_code == 404


def test_api_paginas(cli, cap):
    novas_paginas(cap, 3); png = io.BytesIO(); Image.new("RGB", (400, 600), (9, 9, 9)).save(png, "PNG"); arq = ("x.png", png.getvalue(), "image/png")
    assert cli.put(f"{BASE}/paginas", json={"ordem": ["002", "001"]}).status_code == 400                  # faltou uma: não apaga sem querer
    assert cli.put(f"{BASE}/paginas", json={"ordem": ["003", "001", "002"]}).json()["mapa"] == {"003": "001", "001": "002", "002": "003"}
    assert cli.post(f"{BASE}/paginas", data={"posicao": 1}, files=[("arquivos", arq)]).json()["novas"] == ["002"]
    assert [p["itens"][0]["traducao"] if p["itens"] else None for p in cli.get(BASE).json()["paginas"]] == ["T3", None, "OLÁ!", "T2"]
    assert cli.delete(f"{BASE}/paginas/002").status_code == 200 and len(cli.get(BASE).json()["paginas"]) == 3
    assert cli.post(f"{BASE}/paginas/001/trocar", data={"manter": "true"}, files={"arquivo": arq}).status_code == 200
    assert cli.get(BASE).json()["paginas"][0]["itens"][0]["traducao"] == "T3"
    for p in ("003", "002"):
        cli.delete(f"{BASE}/paginas/{p}")
    assert cli.delete(f"{BASE}/paginas/001").status_code == 400


def test_nada_muda_de_lugar_com_tarefa_rodando(cli, cap):
    from kuroko.fila import JOBS, Job
    j = Job("Obra Teste", "Obra Teste", ["cap001"], "manual", True); j.estado = "rodando"; JOBS[j.id] = j
    try:
        assert cli.put(f"{BASE}/paginas", json={"ordem": ["001"]}).status_code == 409
        assert cli.request("DELETE", "/api/obras/Obra Teste").status_code == cli.put("/api/obras/Obra Teste", json={"nome": "Y"}).status_code == 409
        assert cli.post(f"{BASE}/paginas/001/desenhar").json() == {"ocupado": True}
    finally:
        del JOBS[j.id]


def test_renomear_e_apagar_obra(cli, cap):
    lib = cap.parents[2]; (lib / "Obra Teste" / "Obra Teste - Cap. 001 [PT-BR].cbz").write_text("x"); cli.post("/api/obras", json={"nome": "Outra"})
    assert cli.put("/api/obras/Obra Teste", json={"nome": "outra" if (lib / "OUTRA").exists() else "Outra"}).status_code == 409
    assert cli.put("/api/obras/Obra Teste", json={"nome": ".."}).status_code == 400
    assert cli.put("/api/obras/Obra Teste", json={"nome": "Ação: 2"}).json() == {"id": "Ação 2"}
    assert (lib / "Ação 2" / "Ação 2 - Cap. 001 [PT-BR].cbz").exists() and not (lib / "Obra Teste").exists()
    assert cli.get("/api/obras/Ação 2").json()["nome"] == "Ação: 2"
    assert cli.delete("/api/obras/Ação 2").status_code == 200 and [o["id"] for o in cli.get("/api/obras").json()] == ["Outra"]


def test_dividir_texto_sem_espacos():
    assert edicao._cortar_texto("待ってくれ！俺も行く", .5) == ("待ってくれ！", "俺も行く")
    a, b = edicao._cortar_texto("ちょっと待っていて", .5); assert a and b and a + b == "ちょっと待っていて" and b[0] not in "っょ"
    assert edicao._cortar_texto("HELLO", .5) == ("HELLO", "") and edicao._cortar_texto("WAIT! COME HERE", .4) == ("WAIT!", "COME HERE")


@pytest.mark.parametrize("falha", ["replace", "unlink"])
def test_trocar_imagem_que_falha_mantem_a_original(tmp_path, monkeypatch, falha):
    from pathlib import Path
    from kuroko import paginas
    cap = pagina_falsa(tmp_path); (cap / "input" / "001.png").unlink(); velha = cap / "input" / "001.jpg"
    Image.new("RGB", (400, 600), "red").save(velha); antes = velha.read_bytes(); original = Path.unlink
    def preso(*a, **k):
        raise PermissionError("em uso")
    if falha == "replace":
        monkeypatch.setattr(paginas.os, "replace", preso)
    else:
        monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: preso() if self.suffix == ".jpg" else original(self, *a, **k))
    with pytest.raises(ValueError):
        paginas.trocar(cap, "001", Image.new("RGB", (400, 600), "blue"), True)
    assert velha.read_bytes() == antes and [f.name for f in (cap / "input").iterdir()] == ["001.jpg"]
