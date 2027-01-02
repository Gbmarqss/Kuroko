"""O editor de verdade, num navegador: arrastar o texto, desfazer, caixa nova, pincel, páginas.

Precisa de `pip install playwright` e do Chrome (ou KUROKO_CHROME com o caminho de um Chromium). Sem isso, é pulado."""
import json, os, socket, threading, time
import pytest
from test_arquivos import como_lida
from test_editor import BASE, cap, novas_paginas  # noqa: F401
from test_memoria import falas
from kuroko import edicao, revisao, roteiro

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
            t.on("pageerror", lambda e: erros.append(f"{e} {e.stack}")); t.goto(f"http://127.0.0.1:{porta}/#/obra/Obra Teste/cap/cap001"); t.wait_for_selector("img.pg")
            yield t
            nav.close(); assert not erros
    finally:
        srv.should_exit = True; th.join(10); fila.ESTUDIO.desligar()


def pronto(t):
    t.wait_for_timeout(100); t.wait_for_function("() => !/Atualizando|Salvando|Não salvo|Lendo/.test(document.querySelector('#status').innerText)", timeout=60000)


def arrastar(t, de, para):
    t.mouse.move(*de); t.mouse.down(); t.mouse.move((de[0] + para[0]) / 2, (de[1] + para[1]) / 2, steps=4); t.mouse.move(*para, steps=4); t.mouse.up()


def medida(t, sel):
    """A tela troca as caixas por novas ao redesenhar; medir bem nessa hora devolve None."""
    for _ in range(100):
        if b := t.locator(sel).first.bounding_box():
            return b
        t.wait_for_timeout(20)
    raise AssertionError(f"{sel} não aparece")


def meio(t, sel):
    b = medida(t, sel); return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def test_letreiramento_na_pagina(tela, cap):
    t, w = tela, cap / "work"; ed = lambda: revisao.ler(w)["itens"].get("001#1", {})
    t.keyboard.press("Escape"); t.keyboard.press("3"); t.click("#roteiro .fala >> nth=0"); t.keyboard.press("r"); pronto(t); t.wait_for_selector(".alca.se")
    z = medida(t, ".folha")["width"] / 400; x, y = meio(t, ".caixa.sel")
    arrastar(t, (x, y), (x + 60 * z, y + 200 * z)); pronto(t)
    dx, dy = ed()["desl"]; assert abs(dx - 60) <= 2 and abs(dy - 200) <= 2                       # anda na medida da página, em qualquer zoom
    t.wait_for_selector(".fantasma", state="detached"); a = medida(t, ".caixa.sel"); x, y = meio(t, ".alca.se")
    arrastar(t, (x, y), (x + 80 * z, y + 60 * z)); pronto(t); b = medida(t, ".caixa.sel"); q = ed()["quadro"]
    assert "desl" not in ed() and abs(b["x"] - a["x"]) < 3 and abs(b["width"] - a["width"] - 80 * z) < 4 and q[2] - q[0] > 80      # o canto oposto fica parado
    x, y = meio(t, ".alca.giro"); cx, cy = meio(t, ".caixa.sel"); arrastar(t, (x, y), (cx + 200, cy)); pronto(t); assert abs(ed()["giro"] - 90) < 2
    t.keyboard.press("ArrowRight"); t.keyboard.press("ArrowRight"); t.wait_for_timeout(500); pronto(t); assert ed()["quadro"][0] == q[0] + 2
    for _ in range(4):
        t.keyboard.press("Control+z"); pronto(t)
    assert ed() == {} and t.locator("#bDesf").is_disabled()


def test_caixa_nova_pincel_e_caixas_juntas(tela, cap):
    t, w = tela, cap / "work"; t.keyboard.press("Escape"); t.keyboard.press("n"); f = medida(t, ".folha"); z = f["width"] / 400
    arrastar(t, (f["x"] + 200 * z, f["y"] + 400 * z), (f["x"] + 350 * z, f["y"] + 500 * z)); t.wait_for_selector("#roteiro .fala:has-text('+1')")
    b = [i["box"] for i in edicao.pagina(w, "001")["items"] if i.get("novo")]; assert len(b) == 1 and all(abs(p - q) <= 2 for p, q in zip(b[0], [200, 400, 350, 500]))
    t.keyboard.press("Escape"); t.keyboard.press("Escape"); t.click("#roteiro .fala >> nth=0"); t.click("#roteiro .fala >> nth=1", modifiers=["Shift"]); t.keyboard.press("m")
    t.wait_for_function("() => document.querySelectorAll('#roteiro .fala').length === 2"); pronto(t)
    t.keyboard.press("p"); arrastar(t, (f["x"] + 100 * z, f["y"] + 550 * z), (f["x"] + 200 * z, f["y"] + 550 * z)); t.wait_for_timeout(300); pronto(t)
    tr = edicao.tracos(revisao.ler(w), "001"); assert len(tr) == 1 and abs(tr[0]["pts"][0][0] - 100) <= 2 and abs(tr[0]["pts"][-1][0] - 200) <= 6


def test_rolagem_zoom_e_paginas(tela, cap):
    t = tela; t.keyboard.press("Escape"); mont = lambda: t.locator(".linha-pg").count(); assert mont() < 6                        # só as próximas da tela
    c = medida(t, "#palco"); t.mouse.move(c["x"] + c["width"] / 2, c["y"] + 400)
    for _ in range(6):
        t.mouse.wheel(0, 500); t.wait_for_timeout(60)
    t.wait_for_function("() => !document.querySelector('#status').innerText.startsWith('Página 1 ')")
    t.keyboard.press("Control+0"); a = t.locator("#zNum").inner_text(); t.keyboard.down("Control"); t.mouse.wheel(0, -120); t.keyboard.up("Control"); t.wait_for_timeout(200); assert t.locator("#zNum").inner_text() != a
    t.locator(".mini >> nth=0").drag_to(t.locator(".mini >> nth=2"), target_position={"x": 42, "y": 30}); t.wait_for_selector("#aviso:has-text('Página movida')")
    assert [i["ocr"] for p in ("001", "002", "003") for i in edicao.pagina(cap / "work", p)["items"][:1]] == ["P2", "P3", "HELLO!"]


def test_roteiro_e_psd_na_tela_de_exportar(tela, cap, tmp_path):
    t = tela; como_lida(cap); url = t.url.split("#")[0]
    for k in range(1, 7):
        assert t.request.post(f"{url}{BASE[1:]}/paginas/{k:03d}/desenhar").ok
    (cap.parents[1] / "Obra Teste - Cap. 001 [PT-BR].cbz").write_bytes(b"x")
    t.goto(f"{url}#/obra/Obra Teste/cap/cap001/exportar"); t.wait_for_selector("#ePsd")
    f = tmp_path / "r.docx"; f.write_bytes(roteiro.docx_bytes("X", [("001#1", "", "HELLO!", "E AÍ!", ""), ("009#1", "", "SUMIU", "Z", "")]))
    with t.expect_file_chooser() as c:
        t.click("#eRot")
    c.value.set_files(str(f)); t.wait_for_selector(".mudanca"); m = t.locator("#modal").inner_text()
    assert "1 tradução muda" in m and "OLÁ!" in m and "E AÍ!" in m and "SEM LUGAR NA PÁGINA (1)" in m.upper() and not revisao.ler(cap / "work")["itens"]
    t.click("#rA"); t.wait_for_selector("text=Roteiro aplicado", timeout=60000); assert revisao.ler(cap / "work")["itens"]["001#1"]["translation"] == "E AÍ!"
    t.wait_for_selector("#ePsd"); t.click("#ePsd"); t.wait_for_selector("text=PSD em camadas", timeout=60000)
    # glossário trazido de uma planilha: entra na lista e só vale depois de salvar
    g = tmp_path / "g.csv"; g.write_text("Original;Tradução\nGuild;Guilda\n", encoding="utf-8"); t.goto(f"{url}#/obra/Obra Teste"); t.click("[data-aba=glos]"); t.click("#gMais")
    with t.expect_file_chooser() as c:
        t.click("text=Trazer de uma planilha")
    c.value.set_files(str(g)); t.wait_for_selector("text=1 termo(s) novo(s)"); t.click("#gSalvar"); t.wait_for_timeout(400)
    assert '"Guilda"' in (cap.parents[1] / "biblia.json").read_text(encoding="utf-8")


def test_termo_trocado_no_balao_vale_para_a_obra(tela, cap):
    t = tela; falas(cap, ("THE GUILD!", "A GUILDA!"), ("GUILD WAR", "GUERRA DA GUILDA")); url = t.url.split("#")[0]
    from conftest import responder_tudo
    responder_tudo(cap)
    t.goto(f"{url}#/obra/Obra Teste"); t.wait_for_selector("[data-est=tratamento]"); t.select_option("[data-est=tratamento]", "voce"); t.wait_for_selector("text=Estilo salvo")
    assert json.loads((cap.parents[1] / "biblia.json").read_text(encoding="utf-8"))["estilo"] == {"tratamento": "voce"} and "não gasta de novo" in t.locator("#est").inner_text()
    t.goto(f"{url}#/obra/Obra Teste/cap/cap001"); t.wait_for_selector("#roteiro .fala"); t.click("#roteiro .fala"); t.wait_for_selector("#fTrad")
    t.fill("#fTrad", "O GRÊMIO!"); t.locator("#fTrad").blur(); t.wait_for_selector("#sSim"); assert "Grêmio" in t.locator("#sugestao").inner_text()
    t.click("#sSim"); t.wait_for_selector("#tA"); assert "GUERRA DA GRÊMIO" in t.locator("#modal").inner_text(); t.click("#tA"); t.wait_for_selector("text=Trocado em 1 texto(s)")
    assert revisao.ler(cap / "work")["itens"]["002#1"]["translation"] == "GUERRA DA GRÊMIO" and "Grêmio" in t.locator("#painel").inner_text()


def test_fila_de_revisao(tela, cap):
    t, w = tela, cap / "work"; falas(cap, ("THERE ARE 12 OF THEM!", "SÃO 21!"), ("ARE YOU COMING?", "VOCÊ VEM."))
    from conftest import responder_tudo
    responder_tudo(cap); t.goto(t.url.split("?")[0] + "?modo=rev"); t.reload(); t.wait_for_selector("#roteiro .fala.sel")
    n = lambda: int(t.evaluate("() => (document.querySelector('#filtro .on').innerText.match(/\\d+/) || [0])[0]")); total = n()
    assert "número 12" in t.locator(".motivos").inner_text() and t.locator("#roteiro .sep-pag").count() >= 2
    t.keyboard.press("Enter"); t.keyboard.press("Control+a"); t.keyboard.type("SÃO 12!"); t.keyboard.press("Control+Enter")
    t.wait_for_function(f"() => !document.querySelector('#filtro .on').innerText.includes('({total})')"); pronto(t)
    a = revisao.ler(w)["itens"]["001#1"]; assert a["translation"] == "SÃO 12!" and a["estado"] == "aprovado" and n() == total - 1
    assert t.locator("#roteiro .fala.sel").count() == 1 and "SÃO 12!" not in t.locator("#roteiro").inner_text()      # já está no próximo
    t.keyboard.press("Escape"); t.click("#filtro [data-f=pagina]"); assert "VOCÊ" in t.locator("#roteiro").inner_text() or t.locator("#roteiro .fala").count()
    t.click("#filtro [data-f=fila]"); t.wait_for_selector("#roteiro .sep-pag")


def test_prova_do_cliente_vai_e_volta(tela, cap, tmp_path):
    t = tela; url = t.url.split("#")[0]; cel = t.context.browser.new_page(); erros = []; cel.on("pageerror", lambda e: erros.append(f"{e} {e.stack}"))
    from PIL import Image
    (cap / "output").mkdir(exist_ok=True)
    for f in (cap / "input").iterdir():
        Image.open(f).save(cap / "output" / f"{f.stem}.png")
    (cap.parents[1] / "Obra Teste - Cap. 001 [PT-BR].cbz").write_bytes(b"PK")      # a tela só oferece a prova depois de gerar o capítulo
    t.goto(f"{url}#/obra/Obra Teste/cap/cap001/exportar"); t.wait_for_selector("#pArq")
    with t.expect_download() as d:
        t.click("#pArq")
    d.value.save_as(tmp_path / "prova.html"); cel.goto((tmp_path / "prova.html").as_uri()); assert "Capítulo 1" in cel.title() and cel.locator("figure").count() == 6
    cel.locator("figure").nth(1).click(position={"x": 100, "y": 60}); cel.fill("#t", "Aqui é “tu” — não <b>você</b>"); cel.click("#ok"); cel.wait_for_timeout(400); cel.reload(); assert cel.locator(".pino").count() == 1      # o rascunho sobrevive a fechar a aba
    cel.click("#fim"); cel.click("[data-e=ajustes]"); assert "nome" in cel.locator("#err").inner_text(); cel.fill("#nome", "Ana"); cel.click("[data-e=ajustes]"); txt = cel.input_value("#txt"); assert not erros
    t.click("#pCola"); t.fill("#cT", txt); t.click("#cA"); t.wait_for_selector("#prova .tag:has-text('Pediu ajustes')")
    q, = revisao.ler(cap / "work")["qc"]; assert q["page"] == "002" and q["texto"] == "Aqui é “tu” — não <b>você</b>" and q["autor"] == "Ana"
    t.click("#prova a:has-text('Ver no editor')"); t.wait_for_selector("#painel h3:has-text('Apontamentos')"); assert t.locator("#painel b:has-text('você')").count() == 0


def test_aviso_de_versao_nova(tela):
    t = tela; e = {"versao": "1.1.0", "nova": "2.0.0", "notas": "## What's Changed\n* Editor mais rápido by @x in https://github.com/x/y/pull/1\n* <img src=x onerror=alert(1)>", "mb": 193, "pagina": "https://github.com/", "sozinho": True, "ligado": True, "estado": "", "pct": 0, "erro": ""}
    def rota(r):
        if r.request.method == "POST": e.update(estado="baixando", pct=40)
        elif e["estado"] == "baixando": e.update(estado="pronta", pct=100)
        r.fulfill(json=e)
    t.route("**/api/atualizacao*", rota); t.route("**/api/atualizacao/*", rota); t.goto(t.url.split("#")[0] + "#/ajustes"); t.click("#bVer"); t.wait_for_selector("#vA")
    assert t.locator(".novidades li").all_inner_texts() == ["Editor mais rápido", "<img src=x onerror=alert(1)>"]
    t.click("#vA"); t.wait_for_selector("#vA:has-text('Reiniciar agora')"); t.click("#vX"); assert t.locator("#bNovaV").inner_text() == "Reiniciar para atualizar"


def test_controles_do_programa(tela):
    t = tela; pronto(t); t.keyboard.press("3"); t.click("#roteiro .fala >> nth=0"); t.wait_for_selector("#lF")
    t.click("#lF"); t.keyboard.press("Escape"); t.wait_for_timeout(150); assert t.locator("#roteiro .fala.sel").count() == 1      # fechar a lista não solta o texto
    t.click("#lC"); t.fill(".cor-hex", "#ff8800"); t.keyboard.press("Enter"); t.wait_for_selector(".cor-ui", state="detached"); pronto(t); assert t.input_value("#lC") == "#ff8800"
    n = medida(t, "label.campo:has(#lG) > span"); arrastar(t, (n["x"] + 6, n["y"] + 6), (n["x"] + 46, n["y"] + 6)); pronto(t); assert t.input_value("#lG") == "20"
    t.hover("#fPinc"); t.wait_for_selector(".dica-ui"); assert t.locator(".dica-ui kbd").inner_text() == "P" and t.locator("#fPinc[title]").count() == 0
    t.mouse.move(5, 400); t.wait_for_selector(".dica-ui", state="detached")


def test_kuroko_pro(tela, monkeypatch):
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import base64
    from kuroko import licenca
    k = Ed25519PrivateKey.generate(); t = tela; base = t.url.split("#")[0]; pronto(t)
    t.goto(base + "#/ajustes"); t.wait_for_selector("#bVer"); assert "Kuroko Pro" not in t.inner_text("body")      # sem venda, nem aparece
    monkeypatch.setattr(licenca, "PUBLICA", base64.urlsafe_b64encode(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode().rstrip("="))
    t.reload(); t.click("#bLic"); t.fill("#lcT", "KUROKO-abc"); t.click("#lcA"); t.wait_for_selector("#aviso.erro"); assert t.is_visible("#lcT")
    if pasta := os.environ.get("KUROKO_FOTOS"):
        t.screenshot(path=f"{pasta}/pro1.png")
    t.fill("#lcT", licenca.montar({"id": "1", "nome": "Editora <b>Ação</b>", "ate": ""}, k.sign)); t.click("#lcA"); t.wait_for_selector("#bLicX")
    assert "Editora <b>Ação</b>" in t.inner_text("body")
    if pasta:
        t.screenshot(path=f"{pasta}/pro2.png")
    t.click("#bLicX"); t.click('#modal [data-r="ok"]'); t.wait_for_selector("#bLic")


def test_andamento_a_vista(tela, monkeypatch):
    """Etapa, contagem e porcentagem em qualquer tela; falha em vermelho com o motivo; falta de texto com o botão de pedir o resto."""
    from kuroko import andamento, app, fila
    t = tela; pronto(t); base = t.url.split("#")[0]; vai = threading.Semaphore(0); fim = {"cod": 1, "linhas": []}; pasta = os.environ.get("KUROKO_FOTOS")
    foto = lambda n: pasta and t.screenshot(path=f"{pasta}/{n}.png")

    def rodar(jid, args, env, linha, cancelado, passo=None, **k):
        for f, a, b in (("ler", 7, 20), ("ia", 1, 3), ("letrear", 5, 20)):
            passo(andamento.MARCA + json.dumps({"fase": f, "feito": a, "total": b, "texto": ""})); linha(f"[{f}] linha do registro"); vai.acquire(timeout=30)
        for l in fim["linhas"]:
            linha(l)
        return fim["cod"]
    monkeypatch.setattr(fila.OPERARIO, "rodar", rodar); fila.JOBS.clear()
    monkeypatch.setattr(app, "estado_provedores", lambda conferir=False: [{"id": "codex", "nome": "ChatGPT (Codex CLI)", "tipo": "login", "pronto": True, "detalhe": "0.1"}])
    try:
        t.goto(base + "#/obra/Obra Teste"); t.wait_for_selector("#bTrad"); t.check("#todos"); fim["linhas"] = ["A IA não respondeu e nenhum texto foi traduzido. Motivo: codex saiu da conta"]
        t.click("#bTrad"); t.wait_for_selector(".passos .atual:has-text('Ler as páginas')"); assert "Página 8 de 20" in t.inner_text("#fila") and t.inner_text("#fila .pct") == "16%"; foto("ler")
        t.click("#fila summary"); t.wait_for_timeout(1800); assert t.locator("#fila details[open]").count() == 1           # o registro aberto não se fecha sozinho
        t.click(".logo"); t.wait_for_selector("#bAnda:has-text('Traduzindo 16%')"); foto("inicio"); vai.release(); t.wait_for_selector("#bAnda:has-text('Traduzindo 55%')"); t.click("#bAnda")
        t.wait_for_selector(".passos .atual:has-text('Traduzir')"); assert t.locator(".passos .feito").count() == 1; vai.release(); t.wait_for_selector("#fila :text('5 de 20 páginas prontas')"); foto("letrear"); vai.release()
        t.wait_for_selector("#fila .erro-txt:has-text('codex saiu da conta')"); foto("erro"); assert t.locator("#bAnda").is_hidden()
        fim.update(cod=0, linhas=["[falta] A IA não respondeu 1 parte(s) do capítulo; esses textos ficaram no original. Motivo: limite do plano", "=== pronto em 1s"]); [vai.release() for _ in range(3)]
        t.click("#fila button:has-text('Tentar de novo')"); t.wait_for_selector("#fila .alerta-txt:has-text('limite do plano')"); foto("falta")
        fim["linhas"] = ["=== pronto em 1s"]; [vai.release() for _ in range(3)]; t.click("#fila button:has-text('Pedir o que faltou')"); t.wait_for_selector("#fila .tag.ok:has-text('concluído')"); assert t.locator("#fila .alerta-txt").count() == 0
        t.route("**/testar", lambda r: r.fulfill(json={"texto": "BOM DIA! DORMIU BEM?", "segundos": 6.2})); t.goto(base + "#/ajustes"); t.click("[data-testar=codex]"); t.wait_for_selector(".ok-txt:has-text('BOM DIA! DORMIU BEM?')"); foto("testar")
    finally:
        [vai.release() for _ in range(9)]; fila.JOBS.clear()


def _cbz(caminho, n, cor=200):
    import io, zipfile
    from PIL import Image
    with zipfile.ZipFile(caminho, "w") as z:
        for k in range(n):
            b = io.BytesIO(); Image.new("RGB", (200, 300), (cor, k * 20, 90)).save(b, "PNG"); z.writestr(f"{k + 1}.png", b.getvalue())


def test_importar_varios_capitulos_e_pasta(tela, cap, tmp_path):
    t = tela; url = t.url.split("#")[0]; d = tmp_path / "baixados"; d.mkdir(); caps = lambda o: sorted(c.name for c in (cap.parents[2] / o / "capitulos").glob("cap*"))
    for n in ("Foo Bar - Cap. 027.cbz", "Foo Bar - Cap. 028.cbz", "Obra Teste 1.cbz", "Obra Teste 12.5.cbz"):
        _cbz(d / n, 2)
    t.goto(f"{url}#/"); t.click("#bImp")
    with t.expect_file_chooser() as c:
        t.click("[data-imp=arquivos]")
    c.value.set_files([str(f) for f in d.iterdir()]); t.wait_for_selector(".imp"); m = t.locator("#modal").inner_text()
    assert "já existe" in m and "obra nova" in m and "na estante" in m and not t.locator("[data-o='1'] tr >> nth=0").locator("[data-vai]").is_checked()
    t.fill("[data-o='0'] tr >> nth=1 >> [data-num]", "27"); assert "repetido" in t.locator("[data-o='0']").inner_text(); t.fill("[data-o='0'] tr >> nth=1 >> [data-num]", "28")
    t.click("#iSo"); t.wait_for_selector("text=3 capítulos importados"); assert caps("Foo Bar") == ["cap027", "cap028"] and caps("Obra Teste") == ["cap001", "cap012.5"]
    # uma pasta com um capítulo em cada subpasta, direto na obra
    p = tmp_path / "Foo Bar"
    for n in ("29", "30"):
        (p / f"Capítulo {n}").mkdir(parents=True)
        for k in (1, 2, 10):
            (p / f"Capítulo {n}" / f"{k}.png").write_bytes((cap / "input" / "001.png").read_bytes())
    (p / "leia.txt").write_text("x"); t.goto(f"{url}#/obra/Foo Bar"); t.click("#bAdd")
    with t.expect_file_chooser() as c:
        t.click("[data-imp=pasta]")
    c.value.set_files(str(p)); t.wait_for_selector("text=Adicionar a Foo Bar"); assert "3 páginas" in t.locator(".imp").inner_text() and "1 arquivo ficou de fora" in t.locator("#modal").inner_text()
    t.click("#iSo"); t.wait_for_selector("#caps >> text=Cap. 030"); assert caps("Foo Bar") == ["cap027", "cap028", "cap029", "cap030"]
    # soltar em qualquer lugar da tela
    t.evaluate("""async () => { const r = await fetch('/static/icone.png'), d = new DataTransfer(); d.items.add(new File([await r.blob()], 'a.png', { type: 'image/png' }));
      for (const n of ['dragenter', 'dragover', 'drop']) document.body.dispatchEvent(new DragEvent(n, { bubbles: true, cancelable: true, dataTransfer: d })); }""")
    t.wait_for_selector("text=confira o número"); assert t.locator("[data-num]").input_value() == "31"; t.keyboard.press("Escape"); t.click("#iX")


def test_revisar_aprovar_tudo_e_exportar(tela, cap):
    t = tela; como_lida(cap); url = t.url.split("#")[0]; w = cap / "work"
    for k in range(1, 7):
        assert t.request.post(f"{url}{BASE[1:]}/paginas/{k:03d}/desenhar").ok
    for k in (2, 4):
        revisao.editar(w, f"{k:03d}", 1, {"ocr_fixed": "ARE YOU 12?"})
    from conftest import responder_tudo
    responder_tudo(cap); its = json.loads((w / "respostas.json").read_text(encoding="utf-8")); its += [dict(its[0], page=f"{k:03d}", id=2, action="keep", translation="") for k in range(1, 7)]
    (w / "respostas.json").write_text(json.dumps(its)); (w / "traducao.json").write_text(json.dumps(its)); edicao_ = lambda: revisao.ler(w)
    t.goto(f"{url}#/"); t.goto(f"{url}#/obra/Obra Teste"); t.wait_for_selector("#caps tr"); assert "para revisar" in t.locator("#caps").inner_text(); t.click("#caps >> text=Revisar"); t.wait_for_selector("#rTrad")
    t.fill("#rTrad", "FALA NOVA"); t.click("#bTudo"); t.click("#modal >> text=Aprovar tudo"); t.wait_for_selector("text=Nada para conferir")
    assert all(edicao_()["paginas"][f"{k:03d}"]["aprovada"] for k in range(1, 7)) and t.locator("#peFila").is_hidden()
    t.click("#painel >> text=Exportar"); t.wait_for_selector("#eEst >> text=Em dia", timeout=60000); assert "Antes de publicar" not in t.locator("#app").inner_text()
    cbz = cap.parents[1] / "Obra Teste - Cap. 001 [PT-BR].cbz"; assert cbz.exists() and not t.locator("#eGerar").count()
    # editou e saiu do editor: o arquivo se atualiza sozinho, sem passar pela tela Exportar
    m = cbz.stat().st_mtime_ns; t.goto(f"{url}#/obra/Obra Teste/cap/cap001"); t.wait_for_selector("#roteiro .fala"); t.click("#roteiro .fala"); t.fill("#fTrad", "OUTRA"); t.click("#roteiro .fala >> nth=1"); t.click(".migalha >> text=Obra Teste")
    for _ in range(300):
        if cbz.stat().st_mtime_ns != m:
            break
        t.wait_for_timeout(100)
    assert cbz.stat().st_mtime_ns != m


def test_aprovar_em_branco_e_lado_a_lado(tela, cap):
    """A tradução apagada na Revisão pode ser aprovada: o balão fica sem texto. E a vista fixada em Ajustes vale ao abrir."""
    from conftest import responder_tudo
    t, w = tela, cap / "work"; responder_tudo(cap)
    t.evaluate("() => fetch('/api/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prefs: { vista_rev: 'lado' } }) })")
    t.evaluate("() => localStorage.setItem('kuroko.prefs', JSON.stringify({ vista_rev: 'lado' }))")
    t.goto(t.url.split("?")[0] + "?modo=rev&p=001"); t.reload(); t.wait_for_selector("#painel, #roteiro"); t.click("#filtro [data-f=pagina]")
    assert "on" in t.locator("#vista [data-v=lado]").get_attribute("class")
    t.locator("#roteiro .fala").first.click(); t.wait_for_selector("#rTrad"); assert t.locator("#rVazio").is_hidden()
    t.fill("#rTrad", ""); assert t.locator("#rVazio").is_visible() and t.locator("#rApr").is_enabled() and "on" in t.locator("[data-vz=limpar]").get_attribute("class")
    t.click("#rApr"); t.wait_for_timeout(300); pronto(t); i = revisao.ler(w)["itens"]["001#1"]
    assert (i["action"], i["estado"], i["translation"]) == ("limpar", "aprovado", "")
    t.click("#modos [data-m=trad]"); assert "on" in t.locator("#vista [data-v=trad]").get_attribute("class")           # cada modo com a sua vista


def test_interface_maior_nao_desloca_menus_nem_caixas(tela):
    t = tela; raiz = t.url.split("#")[0]; antes = medida(t, ".caixa")
    t.goto(raiz + "#/ajustes"); t.wait_for_selector("[data-pref=interface]"); t.select_option("[data-pref=interface]", "125")
    t.wait_for_function("() => document.documentElement.style.zoom === '1.25'")
    t.goto(raiz + "#/obra/Obra Teste"); b = medida(t, "#bObra"); t.click("#bObra"); t.wait_for_selector(".menu"); t.evaluate("() => Promise.all(document.querySelector('.menu').getAnimations().map((a) => a.finished))"); m = medida(t, ".menu")
    assert abs(m["y"] - (b["y"] + b["height"] + 6)) < 3 and m["x"] + m["width"] <= 1300 and m["x"] < b["x"] + b["width"]
    t.keyboard.press("Escape"); t.goto(raiz + "#/obra/Obra Teste/cap/cap001"); t.wait_for_selector("img.pg"); pronto(t)
    x, y = meio(t, ".caixa"); t.mouse.click(x, y); t.wait_for_selector("#flut"); c, f = medida(t, ".caixa.sel"), medida(t, "#flut")
    assert c["x"] <= x <= c["x"] + c["width"] and 0 <= f["y"] - c["y"] - c["height"] < 30 and abs(f["x"] - c["x"]) < 30
    assert t.evaluate("() => [document.documentElement.scrollWidth <= innerWidth, document.documentElement.getBoundingClientRect().height <= innerHeight + 1]") == [True, True]
    assert antes


def test_exportar_varios_para_a_pasta(tela, cap, tmp_path):
    """Sem pasta escolhida, pergunta uma vez; depois cada capítulo vai sozinho, e o que não deu aparece com o motivo."""
    import shutil
    from conftest import responder_tudo
    como_lida(cap); responder_tudo(cap); w = cap / "work"; its = json.loads((w / "respostas.json").read_text(encoding="utf-8")); its += [dict(its[0], page=f"{k:03d}", id=2, action="keep", translation="") for k in range(1, 7)]
    (w / "respostas.json").write_text(json.dumps(its)); (w / "traducao.json").write_text(json.dumps(its)); shutil.copytree(cap, cap.parent / "cap002"); shutil.rmtree(cap.parent / "cap002" / "output", ignore_errors=True)
    t = tela; raiz = t.url.split("#")[0]; destino = tmp_path / "rede"
    for k in range(1, 7):
        assert t.request.post(f"{raiz}{BASE[1:]}/paginas/{k:03d}/desenhar").ok
    t.goto(raiz + "#/obra/Obra Teste/cap/cap001/exportar"); t.wait_for_selector("#eEst .tag.ok", timeout=20000)
    t.goto(raiz + "#/obra/Obra Teste"); t.wait_for_selector("#caps tr")
    for c in t.locator(".selc").all():
        c.check()
    t.click("#bSel"); t.get_by_role("menuitem", name="Exportar selecionados").click(); t.fill("#oExp", str(destino)); t.select_option("#oOnde", "geral"); t.click("#oS")
    t.wait_for_selector("#xAbre", timeout=60000); texto = t.locator("#expC").inner_text()
    assert len(list((destino / "Obra Teste").glob("*.cbz"))) >= 1 and "Cap. 001" in texto and "Cap. 002 ainda não foi traduzido" in texto.replace("\n", " ") and t.locator("#expC .ponto.ok").count() >= 1, texto


def test_limite_da_ia_e_auditoria(tela, monkeypatch):
    """A cota acaba no meio: aviso no topo, cartão com as opções, troca de IA. Ctrl+Shift+S abre o painel em qualquer tela."""
    from kuroko import app, fila, limites, registro
    t = tela; pronto(t); base = t.url.split("#")[0]; pasta = os.environ.get("KUROKO_FOTOS"); quem = []
    foto = lambda n: pasta and t.screenshot(path=f"{pasta}/{n}.png")

    def rodar(jid, args, env, linha, cancelado, passo=None, **k):
        quem.append(args[args.index("--provider") + 1]); time.sleep(.3)
        if quem[-1] == "codex":
            linha(limites.LimiteIA("codex", volta=time.time() + 7200).linha()); return 1
        linha("=== pronto em 1s"); return 0
    monkeypatch.setattr(fila.OPERARIO, "rodar", rodar); fila.JOBS.clear(); fila.ESGOTADAS.clear(); registro._VISTOS.clear()
    monkeypatch.setattr(app, "estado_provedores", lambda conferir=False: [{"id": i, "nome": n, "tipo": "login", "pronto": True, "paga": i == "openrouter", "detalhe": "1.0"} for i, n in (("codex", "ChatGPT (Codex CLI)"), ("claude-code", "Claude (Claude Code)"), ("openrouter", "OpenRouter"))])
    monkeypatch.setattr(limites, "uso", lambda p, agora=False: {"linhas": [limites._linha("Sessão (5 h)", 60, time.time() + 7200)], "quando": 0, "erro": "", "informa": True})
    try:
        t.keyboard.press("Control+Shift+S"); t.wait_for_selector(".aud .aud-t tbody tr"); assert t.evaluate("document.querySelector('#app').getBoundingClientRect().bottom <= document.querySelector('.aud').getBoundingClientRect().top + 1"); foto("aud-editor")
        t.keyboard.press("Control+Shift+S"); assert t.locator(".aud").count() == 0
        t.goto(base + "#/obra/Obra Teste"); t.wait_for_selector("#bTrad"); t.check("#todos"); t.click("#bTrad")
        t.wait_for_selector(".limite button:has-text('Esperar e continuar')"); t.wait_for_selector("#bAnda:has-text('Limite da IA')"); foto("limite")
        t.click(".limite [data-lim=esperar]"); t.wait_for_selector(".limite :text('Continua sozinho')"); t.wait_for_selector("#bAnda:has-text('Continua às')") if time.localtime().tm_hour < 21 else None
        t.click(".limite [data-lim=trocar]"); t.wait_for_selector(".menu button:has-text('cobra por uso')"); foto("trocar"); t.click(".menu button:has-text('Claude')")
        t.wait_for_selector("#fila .tag.ok:has-text('concluído')"); assert quem == ["codex", "claude-code"] and "ChatGPT → Claude" in t.inner_text("#fila")
        t.keyboard.press("Control+Shift+S"); t.wait_for_selector(".aud-e:has-text('limite de uso acabou')"); t.wait_for_selector(".aud-g:has-text('ChatGPT')"); assert meio(t, ".aud-e")[0] > medida(t, "#aE")["x"] and meio(t, ".aud-e")[1] > medida(t, "#aE")["y"]; foto("aud-obra"); t.click("#bTema"); foto("aud-escuro"); t.click("#bTema")
        t.goto(base + "#/ajustes"); t.click("#bAud"); assert t.locator(".aud").count() == 0; t.select_option("#limA", "trocar"); t.wait_for_selector("[data-lia]"); foto("ajustes")
        assert t.is_checked("[data-lia=claude-code]") and not t.is_checked("[data-lia=openrouter]"); t.check("[data-lia=openrouter]"); t.wait_for_timeout(300)
        assert t.request.get(base + "api/sistema").json()["limite"] == {"acao": "trocar", "ias": ["codex", "claude-code", "openrouter"]}
    finally:
        fila.JOBS.clear(); fila.ESGOTADAS.clear()


def test_adicionar_ia_por_chave(tela, monkeypatch):
    """Serviço, chave e modelo numa janela só; ao salvar, o teste roda sozinho. O OpenRouter também aceita colar a chave."""
    from kuroko import config, servicos
    t = tela; base = t.url.split('#')[0]; foto = lambda n: os.environ.get("KUROKO_FOTOS") and t.screenshot(path=f"{os.environ['KUROKO_FOTOS']}/{n}.png")
    monkeypatch.setenv("KUROKO_SEM_KEYRING", "1"); monkeypatch.setenv(servicos.VAR["nvidia"], ""); ve = []
    monkeypatch.setattr(servicos, "listar", lambda sid, url=None, chave=None: ve.append(chave) or ["vendor/alfa-8b", "vendor/zeta-70b"])
    t.route("**/api/ia/nvidia/testar", lambda r: r.fulfill(json={"texto": "BOM DIA!", "segundos": 2.1}))
    try:
        t.goto(base + "#/ajustes"); t.wait_for_selector("#bServ"); t.click("#bServ"); t.wait_for_selector("#svC"); assert not t.is_visible("#svU")
        t.select_option("#svI", "outra"); assert t.is_visible("#svU"); t.select_option("#svI", "nvidia"); t.click("#svS"); t.wait_for_selector("#svE:has-text('cole a chave')")
        t.fill("#svC", "nvapi-teste-123456"); foto("serv-chave"); t.click("#svS"); t.wait_for_selector("select#svMo"); t.click("#svS"); t.wait_for_selector("#svE:has-text('escolha o modelo')")
        t.select_option("#svMo", "vendor/zeta-70b"); assert not t.inner_text("#svE"); foto("serv-modelo"); t.click("#svS"); t.wait_for_selector(".ok-txt:has-text('BOM DIA')"); assert ve[0] == "nvapi-teste-123456"
        t.wait_for_selector("[data-modelo=nvidia]"); assert t.input_value("[data-modelo=nvidia]") == "vendor/zeta-70b" and t.locator("[data-modelo=nvidia] option:has-text('Automático')").count() == 0
        foto("serv-pronto"); t.click("#bTema"); t.wait_for_timeout(400); foto("serv-escuro"); t.click("#bTema")
        t.click("[data-servico=nvidia]"); t.wait_for_selector("#svC"); assert t.locator("#svI").count() == 0; t.click("#svX")
        t.click("[data-acao=tirar][data-p=nvidia]"); t.wait_for_selector("[data-testar=nvidia]", state="detached"); assert not servicos.configurados()
        if not t.is_visible("[data-acao=chave][data-p=openrouter]"): t.click(".mais-prov")
        t.click("[data-acao=chave][data-p=openrouter]"); t.wait_for_selector("h2:has-text('OpenRouter')"); t.click("#kc")
    finally:
        os.environ.pop(servicos.VAR["nvidia"], None); config.salvar_cfg(servicos={}, modelos={})
