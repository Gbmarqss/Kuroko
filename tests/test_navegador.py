"""O editor de verdade, num navegador: arrastar o texto, desfazer, caixa nova, pincel, páginas.

Precisa de `pip install playwright` e do Chrome (ou KUROKO_CHROME com o caminho de um Chromium). Sem isso, é pulado."""
import os, socket, threading, time
import pytest
from test_editor import cap, novas_paginas  # noqa: F401
from kuroko import edicao, revisao

pw = pytest.importorskip("playwright.sync_api")
CHROME = os.environ.get("KUROKO_CHROME") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)


@pytest.fixture
def tela(cap):
    import uvicorn
    from kuroko import app, fila
    novas_paginas(cap, 6)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); porta = s.getsockname()[1]
    app.PORTA["n"] = porta
    srv = uvicorn.Server(uvicorn.Config(app.app, host="127.0.0.1", port=porta, log_level="error")); th = threading.Thread(target=srv.run, daemon=True); th.start()
    while not srv.started:
        time.sleep(0.05)
    try:
        with pw.sync_playwright() as p:
            try:
                nav = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch(channel="chrome")
            except pw.Error as e:
                pytest.skip(f"sem navegador: {str(e)[:80]}")
            t = nav.new_page(viewport={"width": 1300, "height": 800}); t.set_default_timeout(15000); erros = []
            t.on("pageerror", lambda e: erros.append(str(e))); t.goto(f"http://127.0.0.1:{porta}/#/obra/Obra Teste/cap/cap001"); t.wait_for_selector("img.pg")
            yield t
            nav.close(); assert not erros
    finally:
        srv.should_exit = True; th.join(10); fila.ESTUDIO.desligar()


def pronto(t):
    t.wait_for_timeout(100); t.wait_for_function("() => !/Atualizando|Salvando|Não salvo|Lendo/.test(document.querySelector('#status').innerText)", timeout=60000)


def arrastar(t, de, para):
    t.mouse.move(*de); t.mouse.down(); t.mouse.move((de[0] + para[0]) / 2, (de[1] + para[1]) / 2, steps=4); t.mouse.move(*para, steps=4); t.mouse.up()


def meio(t, sel):
    b = t.locator(sel).first.bounding_box(); return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def test_letreiramento_na_pagina(tela, cap):
    t, w = tela, cap / "work"; ed = lambda: revisao.ler(w)["itens"].get("001#1", {})
    t.keyboard.press("Escape"); t.keyboard.press("3"); t.click("#roteiro .fala >> nth=0"); t.keyboard.press("r"); pronto(t); t.wait_for_selector(".alca.se")
    z = t.locator(".folha").first.bounding_box()["width"] / 400; x, y = meio(t, ".caixa.sel")
    arrastar(t, (x, y), (x + 60 * z, y + 200 * z)); pronto(t)
    dx, dy = ed()["desl"]; assert abs(dx - 60) <= 2 and abs(dy - 200) <= 2                       # anda na medida da página, em qualquer zoom
    t.wait_for_selector(".fantasma", state="detached"); a = t.locator(".caixa.sel").bounding_box(); x, y = meio(t, ".alca.se")
    arrastar(t, (x, y), (x + 80 * z, y + 60 * z)); pronto(t); b = t.locator(".caixa.sel").bounding_box(); q = ed()["quadro"]
    assert "desl" not in ed() and abs(b["x"] - a["x"]) < 3 and abs(b["width"] - a["width"] - 80 * z) < 4 and q[2] - q[0] > 80      # o canto oposto fica parado
    x, y = meio(t, ".alca.giro"); cx, cy = meio(t, ".caixa.sel"); arrastar(t, (x, y), (cx + 200, cy)); pronto(t); assert abs(ed()["giro"] - 90) < 2
    t.keyboard.press("ArrowRight"); t.keyboard.press("ArrowRight"); t.wait_for_timeout(500); pronto(t); assert ed()["quadro"][0] == q[0] + 2
    for _ in range(4):
        t.keyboard.press("Control+z"); pronto(t)
    assert ed() == {} and t.locator("#bDesf").is_disabled()


def test_caixa_nova_pincel_e_caixas_juntas(tela, cap):
    t, w = tela, cap / "work"; t.keyboard.press("Escape"); t.keyboard.press("n"); f = t.locator(".folha").first.bounding_box(); z = f["width"] / 400
    arrastar(t, (f["x"] + 200 * z, f["y"] + 400 * z), (f["x"] + 350 * z, f["y"] + 500 * z)); t.wait_for_selector("#roteiro .fala:has-text('+1')")
    b = [i["box"] for i in edicao.pagina(w, "001")["items"] if i.get("novo")]; assert len(b) == 1 and all(abs(p - q) <= 2 for p, q in zip(b[0], [200, 400, 350, 500]))
    t.keyboard.press("Escape"); t.keyboard.press("Escape"); t.click("#roteiro .fala >> nth=0"); t.click("#roteiro .fala >> nth=1", modifiers=["Shift"]); t.keyboard.press("m")
    t.wait_for_function("() => document.querySelectorAll('#roteiro .fala').length === 2"); pronto(t)
    t.keyboard.press("p"); arrastar(t, (f["x"] + 100 * z, f["y"] + 550 * z), (f["x"] + 200 * z, f["y"] + 550 * z)); t.wait_for_timeout(300); pronto(t)
    tr = edicao.tracos(revisao.ler(w), "001"); assert len(tr) == 1 and abs(tr[0]["pts"][0][0] - 100) <= 2 and abs(tr[0]["pts"][-1][0] - 200) <= 6


def test_rolagem_zoom_e_paginas(tela, cap):
    t = tela; t.keyboard.press("Escape"); mont = lambda: t.locator(".linha-pg").count(); assert mont() < 6                        # só as próximas da tela
    c = t.locator("#palco").bounding_box(); t.mouse.move(c["x"] + c["width"] / 2, c["y"] + 400)
    for _ in range(6):
        t.mouse.wheel(0, 500); t.wait_for_timeout(60)
    t.wait_for_function("() => !document.querySelector('#status').innerText.startsWith('Página 1 ')")
    t.keyboard.press("Control+0"); a = t.locator("#zNum").inner_text(); t.keyboard.down("Control"); t.mouse.wheel(0, -120); t.keyboard.up("Control"); t.wait_for_timeout(200); assert t.locator("#zNum").inner_text() != a
    t.locator(".mini >> nth=0").drag_to(t.locator(".mini >> nth=2"), target_position={"x": 42, "y": 30}); t.wait_for_selector("#aviso:has-text('Página movida')")
    assert [i["ocr"] for p in ("001", "002", "003") for i in edicao.pagina(cap / "work", p)["items"][:1]] == ["P2", "P3", "HELLO!"]
