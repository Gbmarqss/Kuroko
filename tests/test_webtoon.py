"""Webtoon e manhwa: cortes sem partir balão, detecção em fatias, coreano, fundo colorido e exportação por plataforma."""
import io, json, zipfile
import numpy as np
import pytest
from PIL import Image, ImageDraw
from conftest import RAIZ, pagina_falsa

FONTE = RAIZ / "kuroko" / "fonts" / "ComicNeue-Bold.ttf"


def _detector_falso(monkeypatch):
    """Acha retângulos vermelhos puros: cada um faz o papel de um balão."""
    import cv2
    from kuroko import detect as d, tira
    def achar(img, threshold=0.4):
        a = np.asarray(img.convert("RGB")).astype(int)
        m = ((a[:, :, 0] > 200) & (a[:, :, 1] < 60) & (a[:, :, 2] < 60)).astype(np.uint8)
        _, _, st, _ = cv2.connectedComponentsWithStats(m, 8)
        return [{"label": "bubble", "score": .9, "box": [int(x), int(y), int(x + w), int(y + h)]} for x, y, w, h, _ in st[1:]]
    monkeypatch.setattr(d, "_detectar", achar)
    return tira


def _tira(altura, baloes, w=200):
    rng = np.random.default_rng(1)                      # textura: nenhuma linha é lisa, o detector é sempre consultado
    im = Image.fromarray(rng.integers(90, 180, (altura, w, 3), dtype=np.uint8)); d = ImageDraw.Draw(im)
    for a, b in baloes:
        d.rectangle([40, a, 160, b], fill=(255, 0, 0))
    return im


def _gravar(pasta, im, cortes):
    pasta.mkdir(parents=True)
    for k, (a, b) in enumerate(zip([0] + cortes, cortes + [im.height]), 1):
        im.crop((0, a, im.width, b)).save(pasta / f"{k:03d}.png")


def _inteira(pasta):
    return np.concatenate([np.asarray(Image.open(p).convert("RGB")) for p in sorted(pasta.glob("*.png"))])


# ------------------------------------------------------------------ cortes de entrada
def test_corte_sai_de_cima_do_balao(tmp_path, monkeypatch):
    tira = _detector_falso(monkeypatch)
    baloes = [(280, 340), (500, 560), (880, 960)]
    im = _tira(1200, baloes); _gravar(tmp_path / "input", im, [310, 700, 920])      # 1º e 3º cortes partem balão
    assert tira.preparar(tmp_path) and (tmp_path / "original").exists()
    alt, y = [], 0
    for p in sorted((tmp_path / "input").glob("*.png")):
        y += Image.open(p).height; alt.append(y)
    assert 700 in alt                                                   # corte bom fica onde estava
    assert not any(a < c < b for c in alt for a, b in baloes)
    assert np.array_equal(_inteira(tmp_path / "input"), np.asarray(im))  # nenhum pixel perdido nem repetido
    antes = sorted(p.stat().st_mtime_ns for p in (tmp_path / "input").glob("*"))
    assert tira.preparar(tmp_path) == 0 and antes == sorted(p.stat().st_mtime_ns for p in (tmp_path / "input").glob("*"))


def test_corte_bom_nao_mexe_nos_arquivos(tmp_path, monkeypatch):
    tira = _detector_falso(monkeypatch)
    _gravar(tmp_path / "input", _tira(900, [(100, 200), (700, 760)]), [300, 600])
    assert tira.preparar(tmp_path) == 0 and not (tmp_path / "original").exists()


def test_tira_unica_e_comprida_vira_blocos(tmp_path, monkeypatch):
    tira = _detector_falso(monkeypatch)
    baloes = [(y, y + 60) for y in range(50, 3900, 190)]; im = _tira(4000, baloes)
    _gravar(tmp_path / "input", im, []); tira.preparar(tmp_path)
    hs = [Image.open(p).height for p in sorted((tmp_path / "input").glob("*.png"))]
    assert len(hs) >= 8 and max(hs) < 3 * 200 and np.array_equal(_inteira(tmp_path / "input"), np.asarray(im))
    assert not any(a < c < b for c in np.cumsum(hs) for a, b in baloes)


def test_troca_de_pastas_interrompida_continua(tmp_path, monkeypatch):
    tira = _detector_falso(monkeypatch)
    im = _tira(600, []); _gravar(tmp_path / "original", im, [300]); _gravar(tmp_path / "input.novo", im, [310])
    tira.preparar(tmp_path)
    assert len(list((tmp_path / "input").glob("*.png"))) == 2 and not (tmp_path / "input.novo").exists()


def test_capitulo_ja_lido_como_pagina_nao_muda(tmp_path, monkeypatch):
    tira = _detector_falso(monkeypatch); c = pagina_falsa(tmp_path)
    assert tira.preparar(c) is None and not (c / "original").exists()


def test_sugere_formato():
    from kuroko.tira import sugerir
    assert sugerir([(800, 1280)] * 20) == "tira" and sugerir([(720, 14000)]) == "tira"
    assert sugerir([(1115, 1600)] * 20) == "pagina" and sugerir([(1600, 1200)]) == "pagina" and sugerir([]) == "pagina"


# ------------------------------------------------------------------ detecção em fatias
def test_deteccao_fatiada_nao_perde_nem_duplica(monkeypatch):
    _detector_falso(monkeypatch)
    from kuroko.detect import detect
    baloes = [(y, y + 70) for y in range(20, 2900, 130)] + [(3010, 3760)]      # o último é mais alto que uma fatia
    achados = sorted((d["box"][1], d["box"][3]) for d in detect(_tira(4000, baloes)))
    assert achados == [(a, b + 1) for a, b in baloes]


# ------------------------------------------------------------------ coreano
def test_coreano_configurado(monkeypatch):
    from kuroko import lang, llm, extract
    monkeypatch.setenv("MANGA_SRC_LANG", "ko"); monkeypatch.setenv("MANGA_DST_LANG", "pt-br"); monkeypatch.delenv("MANGA_LEITURA", raising=False)
    assert "ko" in lang.SRC_LANGS and lang.sem_latim() and not lang.rtl() and lang.asiaticos("도망쳐!") == 3
    assert "coreano" in llm.system_prompt() and "MAIÚSCULAS" in llm.system_prompt()
    r = {"action": "translate", "ocr_fixed": "도망쳐!", "translation": "foge, 도망!", "short": ""}
    assert llm.lint(r) == ["coreano na tradução"] and r["translation"].startswith("FOGE")
    assert extract._verified({"text": "도망쳐", "conf": .9}) and not extract._verified({"text": "|l", "conf": .9})


def test_coreano_separa_linhas_coladas():
    from kuroko.ocr_ko import _separar, _tinta
    a = np.full((100, 200, 3), 255, np.uint8); a[10:44, 20:180:3] = 0; a[52:88, 30:170:3] = 0
    for linhas in ([[10, 5, 190, 95]], [[10, 5, 190, 60], [20, 40, 180, 95]]):      # duas numa caixa; caixas sobrepostas
        assert [(l[1], l[3]) for l in _separar(_tinta(a), linhas)] == [(10, 44), (52, 88)]


# ------------------------------------------------------------------ fundo colorido
def _degrade(a, b, w=480, h=260):
    t = np.linspace(0, 1, h)[:, None, None]
    return Image.fromarray(np.broadcast_to(np.array(a) * (1 - t) + np.array(b) * t, (h, w, 3)).astype(np.uint8))


@pytest.mark.parametrize("tipo", ["text_bubble", "text_free"])
@pytest.mark.parametrize("a,b,cor", [((0, 0, 0), (0, 0, 0), "white"), ((20, 30, 90), (120, 60, 180), "white"),
                                     ((255, 225, 235), (255, 190, 210), "#a01040"), ((255, 255, 255), (205, 225, 250), "black")])
def test_apaga_texto_em_fundo_escuro_colorido_e_degrade(tipo, a, b, cor):
    from kuroko.fontmatch import text_style
    from kuroko.render import clean, over_art, typeset
    from kuroko.texto import Fonte
    f = Fonte(FONTE, 30); fundo = _degrade(a, b)
    if tipo == "text_bubble":                      # balão sobre arte de outra cor
        m = Image.new("L", fundo.size, 0); ImageDraw.Draw(m).ellipse([30, 30, 450, 230], fill=255)
        limpo = Image.new("RGB", fundo.size, (90, 160, 60)); limpo.paste(fundo, (0, 0), m)
        ImageDraw.Draw(limpo).ellipse([30, 30, 450, 230], outline="gray", width=3)
    else:
        limpo = fundo
    im, segs = limpo.copy(), []
    for k, l in enumerate(("WHERE DID YOU", "HIDE THE SWORD?")):
        x, y = 240 - f.largura(l) / 2, 95 + 36 * k; f.desenhar(im, x, y, l, cor)
        segs.append({"text": l, "conf": .95, "box": [int(v) for v in f.caixa(l, x, y)]})
    bs = [s["box"] for s in segs]; box = [min(v[0] for v in bs), bs[0][1], max(v[2] for v in bs), bs[1][3]]
    it = {"id": 1, "kind": tipo, "box": box, "bubble": [30, 30, 450, 230] if tipo == "text_bubble" else None,
          "ocr": "WHERE DID YOU HIDE THE SWORD?", "segments": segs}
    st = text_style(im, it)
    assert st["fill"] == cor and (tipo == "text_bubble" or not over_art(im, it))
    saida, liso = clean(im, it, st)
    assert liso and np.abs(np.asarray(saida, int) - np.asarray(limpo, int)).max() <= 8      # sem sobra, sem mancha, contorno intacto
    assert typeset(saida, it, "ONDE VOCÊ ESCONDEU A ESPADA?", "", FONTE.name, st)["fit"]


def test_balao_branco_sobre_cor_nao_vaza():
    """O retângulo do texto passa do balão oval nos cantos: o céu atrás não pode ser pintado."""
    from kuroko.render import clean
    from kuroko.texto import Fonte
    f = Fonte(FONTE, 30); base = _degrade((165, 245, 220), (185, 250, 235)); d = ImageDraw.Draw(base)
    d.ellipse([48, 55, 432, 177], fill="white", outline="#d8d8d8"); im = base.copy()
    for k, l in enumerate(("I THINK WE ARE GOING", "TO LOVE THIS PLACE!")):
        f.desenhar(im, 240 - f.largura(l) / 2, 82 + 34 * k, l, "black")
    s, _ = clean(im, {"id": 1, "kind": "text_bubble", "box": [72, 72, 408, 158], "ocr": "X"}, {})
    assert np.abs(np.asarray(s, int) - np.asarray(base, int)).max() <= 8


# ------------------------------------------------------------------ exportação
def test_cortes_de_saida():
    from kuroko.tira import cortes_saida
    fx = [(y, y + 150) for y in range(100, 9000, 260)]
    c, forc = cortes_saida(9200, 1280, fx); lim = [0] + c + [9200]
    assert forc == 0 and all(0 < b - a <= 1280 for a, b in zip(lim, lim[1:])) and not any(a < y < b for y in c for a, b in fx)
    c, forc = cortes_saida(3000, 1000, [(200, 2500)])          # balão mais alto que a fatia: corta e avisa
    assert forc == 2 and all(b - a <= 1000 for a, b in zip([0] + c, c + [3000]))
    assert cortes_saida(900, 1000, []) == ([], 0)
    assert cortes_saida(2010, 1000, [])[0][-1] <= 1760          # sem lasca de 10 px no fim


def _capitulo_traduzido(lib, w=1000):
    c = pagina_falsa(lib); im = _tira(5000, [], w)
    for d in ("input", "output"):
        for p in (c / d).glob("*") if (c / d).exists() else []:
            p.unlink()
        (c / d).mkdir(exist_ok=True)
        for k in range(2):
            im.crop((0, 2500 * k, w, 2500 * k + 2500)).save(c / d / f"{k + 1:03d}.png")
    (c / "work" / "001.json").write_text(json.dumps({"page": "001", "size": [w, 2500], "items": [
        {"id": 1, "kind": "text_bubble", "box": [10, 1400, 900, 1700], "bubble": None, "ocr": "A", "ocr_conf": 1, "flags": []}]}))
    (c / "output" / "relatorio.json").write_text(json.dumps({"items": [{"page": "002", "id": 1, "rect": [10, 600, 500, 800]}]}))
    (c / "work" / "documento.json").write_text(json.dumps({"tipo": "tira", "folhas": []}))
    return c


def test_fatias_pela_api(tmp_path):
    from fastapi.testclient import TestClient
    from kuroko.app import app
    lib = tmp_path / "lib"; cdir = _capitulo_traduzido(lib); c = TestClient(app, base_url="http://127.0.0.1")
    b = "/api/obras/Obra Teste/cap/cap001"
    assert c.get(b).json()["formato"] == "tira" and [f["id"] for f in c.get(f"{b}/exportar").json()["fatias"]] == ["webtoon", "720", "760"]
    for saida, larg, alt in (("webtoon", 800, 1280), ("720", 720, 1000)):
        r = c.post(f"{b}/fatias/{saida}").json()
        assert not r["avisos"]
        with zipfile.ZipFile(lib / "Obra Teste" / r["arquivo"]) as z:
            ims = [Image.open(io.BytesIO(z.read(n))) for n in sorted(z.namelist())]
        assert len(ims) == r["imagens"] and all(i.width == larg and i.height <= alt for i in ims)
        esc = larg / 1000; ys = np.cumsum([i.height for i in ims])[:-1] / esc
        assert abs(sum(i.height for i in ims) - 5000 * esc) <= len(ims)
        assert not any(p < y < q for y in ys for p, q in ((1405, 1695), (3105, 3295)))      # texto original e legenda deslocada
    assert "Fatias em JPG" in {a["tipo"] for a in c.get(f"{b}/exportar").json()["arquivos"]}
    assert c.post(f"{b}/fatias/outra").status_code == 400
    from kuroko import fila                                                       # no meio de um redesenho as páginas são velhas e novas misturadas
    j = fila.Job("Obra Teste", "Obra Teste", ["cap001"], "manual", True, ["001"], tipo="redesenhar"); fila.JOBS[j.id] = j
    assert c.post(f"{b}/fatias/webtoon").status_code == c.get(f"{b}/png.zip").status_code == 409
    j.estado = "concluído"; assert c.get(f"{b}/png.zip").status_code == 200; del fila.JOBS[j.id]
    (cdir / "output" / "002.png").unlink(); assert c.post(f"{b}/fatias/webtoon").status_code == 409


def test_formato_da_obra(tmp_path):
    from fastapi.testclient import TestClient
    from kuroko.app import app
    c = TestClient(app, base_url="http://127.0.0.1")
    def png(w, h):
        b = io.BytesIO(); Image.new("RGB", (w, h), "white").save(b, "PNG"); return b.getvalue()
    for nome, tam, esperado in (("Manhwa", (80, 400), "tira"), ("Manga", (110, 160), "pagina")):
        c.post("/api/obras", json={"nome": nome})
        r = c.post(f"/api/obras/{nome}/capitulos", data={"numero": "1"}, files=[("arquivos", ("1.png", png(*tam), "image/png"))]).json()
        assert r["formato"] == esperado and r["adivinhou"] and c.get(f"/api/obras/{nome}").json()["formato"] == esperado
    r = c.post("/api/obras/Manga/capitulos", data={"numero": "2"}, files=[("arquivos", ("1.png", png(80, 400), "image/png"))]).json()
    assert r["formato"] == "pagina" and not r["adivinhou"]                          # não troca o formato no meio da obra
    assert c.put("/api/obras/Manga/formato", json={"formato": "tira"}).json() == {"formato": "tira"}
    assert c.put("/api/obras/Manga/formato", json={"formato": "x"}).status_code == 400


def test_obra_antiga_continua_em_paginas(tmp_path):
    from kuroko.tira import definir
    def cap(raiz, n, lido=False):
        p = tmp_path / raiz / f"cap{n:03d}"; (p / "input").mkdir(parents=True); Image.new("RGB", (80, 400)).save(p / "input" / "001.png")
        if lido:
            (p / "work").mkdir()
        return p
    b = {}; assert definir(b, cap("nova", 1)) and b["formato"] == "tira"
    b = {}; assert not definir(b, cap("lida", 1, True)) and b["formato"] == "pagina"
    cap("velha", 1, True); b = {}; assert not definir(b, cap("velha", 2)) and b["formato"] == "pagina"
    c = cap("caiu", 1); (c / "work").mkdir(exist_ok=True); (c / "work" / "tira.json").write_text("{}")
    b = {}; assert definir(b, c) and b["formato"] == "tira"                                      # interrompida: retoma como tira


def test_lote_em_tira_le_da_esquerda(tmp_path, monkeypatch):
    import os
    from kuroko import batch
    visto = {}
    monkeypatch.setattr(batch, "preparar", lambda ch: visto.setdefault("preparou", ch))
    def falso(*a, **k):
        visto["leitura"] = os.environ["MANGA_LEITURA"]; raise SystemExit("chega")
    monkeypatch.setattr(batch, "translate_chapter", falso); monkeypatch.setenv("MANGA_LEITURA", ""); monkeypatch.setenv("MANGA_SRC_LANG", "en"); monkeypatch.setenv("MANGA_DST_LANG", "pt-br")
    p = tmp_path / "cap1"; p.mkdir(); Image.new("RGB", (10, 10)).save(p / "1.png")
    with pytest.raises(SystemExit):
        batch.main([str(p), "--series", "X", "--lib", str(tmp_path / "l"), "--formato", "tira"])
    assert visto["leitura"] == "ltr" and visto["preparou"].name == "cap001"


@pytest.mark.parametrize("lido,obra", [("pagina", "tira"), ("tira", "pagina")])
def test_redesenhar_mantem_o_formato_do_capitulo(tmp_path, monkeypatch, lido, obra):
    """Trocar o formato da obra e redesenhar não muda um capítulo já lido (nem a ordem de leitura dele)."""
    import os
    from kuroko import batch
    from kuroko.app import _formato_cap
    lib = tmp_path / "lib"; c = pagina_falsa(lib); bp = lib / "Obra Teste" / "biblia.json"
    j = c / "work" / "001.json"; d = json.loads(j.read_text(encoding="utf-8"))
    for i in d["items"]:
        i["segments"] = [{"text": i["ocr"], "conf": i["ocr_conf"], "box": i["box"]}]; i["refined"] = True      # já relido: não carrega modelos
    j.write_text(json.dumps(dict(d, sfx_checked=True)))
    for k, v in (("MANGA_LEITURA", ""), ("MANGA_SRC_LANG", "en"), ("MANGA_DST_LANG", "pt-br")):
        monkeypatch.setenv(k, v)
    def redesenhar():
        batch.main([str(c), "--series", "Obra Teste", "--lib", str(lib), "--provider", "manual", "--skip-extract"])
        return json.loads((c / "work" / "documento.json").read_text(encoding="utf-8"))["tipo"]
    (c / "work" / "documento.json").write_text(json.dumps({"tipo": lido, "folhas": []}))
    bp.write_text(json.dumps({"series": "Obra Teste", "formato": obra}))
    assert redesenhar() == lido and _formato_cap(c, {"formato": obra}) == lido
    assert json.loads(bp.read_text(encoding="utf-8"))["formato"] == obra and os.environ["MANGA_LEITURA"] == ("ltr" if lido == "tira" else "")


def test_capitulo_sem_registro_ou_nao_lido(tmp_path):
    from kuroko.tira import do_capitulo
    c = pagina_falsa(tmp_path); assert do_capitulo(c / "work", {"formato": "tira"}) == "pagina"      # feito na versão antiga
    n = tmp_path / "novo"; n.mkdir(); (n / "documento.json").write_text('{"tipo": "pagina", "folhas": []}')
    assert do_capitulo(n, {"formato": "tira"}) == "tira"                                            # caiu antes de ler: ainda dá para trocar


def test_ceu_em_volta_do_balao_nao_vira_cor_da_letra():
    """A caixa do texto passa dos cantos do balão redondo: a letra preta continua preta."""
    from PIL import Image, ImageDraw
    from kuroko.texto import Fonte
    from kuroko.fontmatch import FONTS, text_style
    im = Image.new("RGB", (500, 220), (152, 205, 216)); ImageDraw.Draw(im).ellipse([30, 30, 470, 190], fill="white", outline="black")
    f = Fonte(str(FONTS / "ComicNeue-Bold.ttf"), 26); caixa = [70, 60, 430, 160]
    for k, t in enumerate(("WE ALWAYS WANTED", "A SUMMER HOME", "IN TUSCANY")):
        f.desenhar(im, 250 - f.largura(t) / 2, 66 + 30 * k, t, "black", 0, "white")
    st = text_style(im, {"kind": "text_bubble", "box": caixa, "segments": []}); assert st["fill"] == "black" and not st["outlined"]
