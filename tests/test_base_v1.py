"""Base da v1.0: motor de texto, documento (página ou tira), camada limpa, bíblia e fila persistente."""
import json, os, time
import numpy as np
import pytest
from PIL import Image
from conftest import RAIZ, pagina_falsa

FONTES = RAIZ / "kuroko" / "fonts"


# ------------------------------------------------------------------ texto
@pytest.mark.parametrize("fonte,texto", [("ComicNeue-Bold.ttf", "AVATAR, “AÇÃO!”"), ("Anton-Regular.ttf", "office")])
def test_largura_proporcional_ao_tamanho(fonte, texto):
    from kuroko.texto import Fonte
    f = Fonte(FONTES / fonte, 40)
    assert 0 < f.largura(texto) and f.largura(texto) == pytest.approx(2 * Fonte(FONTES / fonte, 20).largura(texto))


def test_texto_igual_em_todo_sistema():
    """Valores fixos: se Windows e Linux divergirem, a quebra de linha muda de um para outro."""
    from kuroko.texto import Fonte
    esperado = json.loads((RAIZ / "tests" / "larguras.json").read_text(encoding="utf-8"))
    for nome, (texto, larg, caixa) in esperado.items():
        f = Fonte(FONTES / nome, 32)
        assert f.largura(texto) == pytest.approx(larg, abs=1e-3), nome
        assert f.caixa(texto, 10, 10, 2) == caixa, nome


def test_kerning_aplicado():
    from kuroko.texto import Fonte
    f = Fonte(FONTES / "Anton-Regular.ttf", 100)
    assert f.largura("AVAVA") < sum(f.largura(c) for c in "AVAVA") - 1


def test_desenha_dentro_da_caixa_e_corta_na_borda():
    from kuroko.texto import Fonte
    f = Fonte(FONTES / "ComicNeue-Bold.ttf", 30); im = Image.new("RGB", (300, 80), "white")
    f.desenhar(im, 20, 20, "CORAÇÃO", "black", 2, "red")
    ys, xs = np.nonzero(np.array(im.convert("L")) < 250); c = f.caixa("CORAÇÃO", 20, 20, 2)
    assert c[0] <= xs.min() and xs.max() < c[2] and c[1] <= ys.min() and ys.max() < c[3]
    assert xs.min() - c[0] <= 3 and c[2] - xs.max() <= 4
    f.desenhar(im, -15, 65, "BORDA"); f.desenhar(im, 5000, 5000, "FORA"); f.desenhar(im, 0, 0, "")


# ------------------------------------------------------------------ documento
def test_tira_junta_balao_cortado(tmp_path):
    from kuroko.documento import Documento, Paginas, TIRA
    for n, cor, w in (("001", "red", 100), ("002", "blue", 80), ("003", "green", 100)):
        Image.new("RGB", (w, 50), cor).save(tmp_path / f"{n}.png")
    d = Documento.montar(tmp_path, TIRA)
    assert (d.largura, d.altura) == (100, 150) and d.folha("002").x == 10
    assert d.para_tira("002", [0, 0, 10, 10]) == [10, 50, 20, 60]
    assert d.para_folhas([5, 40, 95, 60]) == [("001", [5, 40, 95, 50]), ("002", [0, 0, 80, 10])]
    r = d.recorte(Paginas(tmp_path.glob("*.png")).__getitem__, [5, 40, 95, 60])
    assert r.size == (90, 20) and r.getpixel((40, 5)) == (255, 0, 0) and r.getpixel((40, 15)) == (0, 0, 255)
    assert r.getpixel((0, 15)) == (255, 255, 255)
    d.salvar(tmp_path / "documento.json"); e = Documento.ler(tmp_path / "documento.json")
    assert (e.tipo, e.altura, [f.y for f in e.folhas]) == (TIRA, 150, [0, 50, 100])


def test_paginas_soltas_e_memoria(tmp_path):
    from kuroko.documento import Documento, Paginas
    for n in range(1, 6):
        Image.new("RGB", (10, 20 + n)).save(tmp_path / f"{n:03d}.png")
    d = Documento.montar(tmp_path)
    assert d.altura == 25 and d.para_tira("003", [1, 2, 3, 4]) == [1, 2, 3, 4]
    with pytest.raises(ValueError):
        d.para_folhas([0, 0, 1, 1])
    p = Paginas(tmp_path.glob("*.png"), guardar=2)
    [p[f"{n:03d}"] for n in range(1, 6)]
    assert len(p._mem) == 2 and "005" in p and "009" not in p


@pytest.mark.parametrize("modo", ["RGBA", "LA", "P"])
def test_transparencia_vira_branco(tmp_path, modo):
    from kuroko.documento import abrir_rgb
    im = Image.new("RGBA", (4, 1), (200, 0, 90, 0)); im.putpixel((0, 0), (0, 0, 0, 255))    # cor escondida no transparente
    if modo == "P":
        im = Image.new("P", (4, 1), 1); im.putpalette([0, 0, 0, 200, 0, 90]); im.putpixel((0, 0), 0); im.info["transparency"] = 1
    else:
        im = im.convert(modo)
    im.save(tmp_path / "a.png"); r = abrir_rgb(tmp_path / "a.png")
    assert r.mode == "RGB" and r.getpixel((0, 0)) == (0, 0, 0) and r.getpixel((2, 0)) == (255, 255, 255)


# ------------------------------------------------------------------ camada limpa
def test_camada_limpa_reaproveitada(tmp_path, monkeypatch):
    from kuroko import limpa
    n = []
    monkeypatch.setattr(limpa, "clean", lambda img, it, st: (n.append(it["id"]) or Image.new("RGB", img.size, "gray"), np.True_))
    org = tmp_path / "001.png"; Image.new("RGB", (30, 30), "white").save(org); im = Image.open(org).convert("RGB")
    it = {"id": 1, "kind": "text_bubble", "box": [1, 1, 9, 9], "ocr": "HI"}; st = {"fill": "black"}
    a, l = limpa.camada(tmp_path, org, im, [(it, st)])
    b, l2 = limpa.camada(tmp_path, org, im, [(it, st)])
    assert n == [1] and l == l2 == {1: True} and a.tobytes() == b.tobytes() and im.getpixel((0, 0)) == (255, 255, 255)
    limpa.camada(tmp_path, org, im, [(dict(it, box=[1, 1, 12, 9]), st)]); assert n == [1, 1]      # caixa mudou
    (tmp_path / "limpa" / "001.png").write_bytes(b"quebrado")
    limpa.camada(tmp_path, org, im, [(dict(it, box=[1, 1, 12, 9]), st)]); assert n == [1, 1, 1]   # arquivo estragado
    Image.new("RGB", (31, 30), "white").save(org)
    limpa.camada(tmp_path, org, im, [(dict(it, box=[1, 1, 12, 9]), st)]); assert n == [1] * 4     # página trocada


def test_dois_textos_no_mesmo_balao_nao_se_invadem():
    from kuroko.render import area_mask
    im = Image.new("RGB", (200, 100), "white")
    a = {"kind": "text_bubble", "box": [20, 30, 90, 70], "bubble": [0, 0, 200, 100]}; viz = [110, 30, 180, 70]
    livre, _ = area_mask(im, a); com, _ = area_mask(im, a, [viz])
    assert livre[50, 150] and not com[50, 111:179].any() and com[50, 55]


def test_redesenhar_uma_pagina_gera_as_que_faltam(isolado):
    """Sem modelos: 2 páginas já lidas e traduzidas; pede só a 002 e depois só a 001."""
    from kuroko.run import translate_chapter
    c = pagina_falsa(isolado / "lib"); (c / "work" / "llm_bloco_001-001.json").unlink()
    from PIL import ImageDraw
    itens = []
    for n in ("001", "002"):
        im = Image.new("RGB", (400, 600), "white"); ImageDraw.Draw(im).text((60, 40), "HELLO", fill="black"); im.save(c / "input" / f"{n}.png")
        seg = [{"text": "HELLO", "box": [55, 38, 110, 54], "conf": 0.9}]
        (c / "work" / f"{n}.json").write_text(json.dumps({"page": n, "size": [400, 600], "sfx_checked": True, "items": [
            {"id": 1, "kind": "text_bubble", "box": [50, 30, 200, 80], "bubble": [5, 5, 300, 200], "ocr": "HELLO", "ocr_conf": 0.9,
             "flags": [], "segments": seg, "refined": True}]}))
        itens.append({"page": n, "id": 1, "ocr_fixed": "HELLO", "action": "translate", "translation": "OLÁ", "short": "OLÁ",
                      "confidence": 0.95, "needs_image": False, "note": "", "is_sfx": False})
    (c / "work" / "llm_bloco_001-002.json").write_text(json.dumps({"items": itens, "glossary": [], "chapter_summary": "resumo"}))
    b = {}; rodar = lambda **k: translate_chapter(c / "input", c / "work", c / "output", "manual", b, True, **k)          # sem cap: sai da pasta cap001
    assert len(rodar(only={"002"})[0]) == 2
    antes = (c / "output" / "002.png").stat().st_mtime_ns
    rodar(only={"001"})
    assert (c / "output" / "002.png").stat().st_mtime_ns == antes and b["summaries"] == [{"cap": "001", "resumo": "resumo"}]
    t = json.loads((c / "work" / "traducao.json").read_text(encoding="utf-8"))
    assert len(t) == 2 and all(x["font"] for x in t)
    assert {r["page"] for r in json.loads((c / "output" / "relatorio.json").read_text(encoding="utf-8"))["items"]} == {"001", "002"}


# ------------------------------------------------------------------ bíblia
def test_resumo_unico_por_capitulo(tmp_path):
    from kuroko import biblia
    for c, t in (("001", "um"), ("002", "dois")):
        d = tmp_path / "capitulos" / f"cap{c}" / "output"; d.mkdir(parents=True)
        (d / "relatorio.json").write_text(json.dumps({"summary": t}))
    b = biblia.arrumar({"summaries": ["um", "dois", "um", "", "solto", "solto"]}, tmp_path)
    assert b["summaries"] == [{"cap": "", "resumo": "solto"}, {"cap": "001", "resumo": "um"}, {"cap": "002", "resumo": "dois"}]
    for _ in range(3):
        biblia.guardar_resumo(b, "002", "dois novo")
    biblia.guardar_resumo(b, "001", ""); biblia.guardar_resumo(b, "010.5", "dez e meio")
    assert [s["resumo"] for s in b["summaries"]] == ["solto", "um", "dois novo", "dez e meio"]
    assert biblia.para_ia(b, "002")["summaries"] == ["solto", "um"]           # nem o próprio, nem os seguintes
    assert biblia.para_ia(b, "011", 2)["summaries"] == ["dois novo", "dez e meio"]
    assert len(b["summaries"]) == 4


# ------------------------------------------------------------------ fila
@pytest.fixture
def fila(isolado):
    from kuroko import fila as f
    f.JOBS.clear(); yield f
    f.OPERARIO.desligar(); f.JOBS.clear()


def _esperar(job, estados, s=60):
    fim = time.time() + s
    while job.estado not in estados and time.time() < fim:
        time.sleep(0.05)
    assert job.estado in estados, job.log
    return job


def test_operario_serve_varias_tarefas(fila):
    env = dict(os.environ, PYTHONUTF8="1"); log = []
    pedido = ["pasta-que-não-existe", "--series", "Obra"]
    assert fila.OPERARIO.rodar("a", pedido, env, log.append) == 1 and "precisa ser uma pasta" in log[-1]
    pid = fila.OPERARIO.proc.pid
    assert fila.OPERARIO.rodar("b", ["--opcao-errada"], env, log.append) == 2
    assert fila.OPERARIO.proc.pid == pid                                       # erro não derruba o processo
    fila.OPERARIO.rodar("c", pedido, dict(env, ANTHROPIC_API_KEY="nova"), log.append)
    assert fila.OPERARIO.proc.pid != pid                                       # chave nova: processo novo
    p = fila.OPERARIO.proc; fila.OPERARIO.descansar(); assert p.poll() is not None


def test_operario_para_se_a_interface_fechar(tmp_path):
    """Entrada fechada no meio de uma tarefa: o processo sai na hora em vez de seguir gastando a cota da IA."""
    import subprocess, sys
    (tmp_path / "kuroko_lento.py").write_text(
        "import time\nfrom kuroko import batch, operario\n"
        "batch.main = lambda a, adiar=None: (print('comecou', flush=True), time.sleep(60))\noperario.main()\n")
    p = subprocess.Popen([sys.executable, "-u", str(tmp_path / "kuroko_lento.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, env=dict(os.environ, PYTHONPATH=str(RAIZ), PYTHONUTF8="1"))
    p.stdin.write('{"id": "x", "args": []}\n'); p.stdin.flush()
    assert p.stdout.readline().strip() == "comecou"
    p.stdin.close(); assert p.wait(15) == 1


def test_fila_sobrevive_ao_fechamento(fila, monkeypatch):
    from fastapi.testclient import TestClient
    from kuroko.app import app
    lib = fila.config.biblioteca(); pagina_falsa(lib); pagina_falsa(lib, cap="cap002")
    j = fila.Job("Obra Teste", "Obra Teste", ["cap002", "cap001"], "manual", False)
    j.estado, j.feitos = "rodando", 1; fila.JOBS[j.id] = j; j._linha("lendo"); fila.salvar()
    fila.JOBS.clear(); fila.restaurar(); v = fila.JOBS[j.id]                   # "abriu de novo"
    assert v.estado == "interrompido" and v.caps == ["cap001", "cap002"] and v.log == ["lendo"]
    pedidos = []
    monkeypatch.setattr(fila.OPERARIO, "rodar", lambda i, args, *a, **k: pedidos.append(args) or 0)
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.post(f"/api/jobs/{j.id}/retomar").status_code == 200
    _esperar(v, ["concluído"])
    assert "cap002" in pedidos[0][0] and len(pedidos) == 1 and "--skip-extract" in pedidos[0]
    assert not any("cap001" in a for a in pedidos[0])                          # o que já estava pronto não repete
    disco = lambda: json.loads((fila.config.pasta_config() / "fila.json").read_text(encoding="utf-8"))[0]["estado"]
    fim = time.time() + 10
    while disco() != "concluído" and time.time() < fim:      # o disco é gravado logo depois do estado na memória
        time.sleep(0.02)
    assert disco() == "concluído"


def test_cancelar_rodando_e_na_fila(fila, monkeypatch):
    import threading
    solta = threading.Event()
    monkeypatch.setattr(fila.OPERARIO, "rodar", lambda *a, **k: solta.wait(20) and 1)
    monkeypatch.setattr(fila.OPERARIO, "desligar", lambda **k: solta.set())
    a, b = (fila.Job("O", "O", ["cap001"], "manual", True) for _ in range(2))
    fila.enfileirar(a); _esperar(a, ["rodando"]); fila.enfileirar(b)
    fila.cancelar(b); assert b.estado == "cancelado" and not solta.is_set()    # cancelar o 2º não mata o 1º
    fila.cancelar(a); time.sleep(0.3)
    assert a.estado == b.estado == "cancelado"
