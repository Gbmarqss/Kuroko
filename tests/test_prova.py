import base64, hashlib, json, os, re, sys, time
from pathlib import Path
import pytest
from PIL import Image
from starlette.testclient import TestClient
from conftest import pagina_falsa
from test_app import cli  # noqa: F401
from kuroko import config, link, paginas, prova, revisao

BASE = "/api/obras/Obra Teste/cap/cap001"


@pytest.fixture
def cap(isolado):
    c = pagina_falsa(Path(isolado) / "lib"); (c / "output").mkdir()
    for k in (1, 2, 3):
        Image.new("RGB", (400, 600), (250, 250, 250 - k)).save(c / "input" / f"{k:03d}.png"); Image.new("RGB", (400, 600), (250, 250, 200 - k)).save(c / "output" / f"{k:03d}.png")
    yield c
    link.LINKS.clear(); link.desligar()


def resp(pac, estado="ajustes", **k):
    return {"prova": pac["id"], "estado": estado, "nome": "Ana", "recado": "", "comentarios": [{"id": "a1", "pagina": "002", "x": 40.5, "y": 12, "texto": "Trocar “você” por “tu”"}], **k}


def codigo(r):
    return "Oi! Segue:\n\n1. Página 2: trocar\n\n[kuroko:" + base64.urlsafe_b64encode(json.dumps(r, ensure_ascii=False).encode()).decode().rstrip("=") + "]\nAbraço"


def test_arquivo_funciona_sozinho_e_a_resposta_vira_qc(cli, cap):
    r = cli.post(f"{BASE}/prova/arquivo"); assert r.status_code == 200, r.text
    b = cli.get(f"/api/obras/Obra Teste/arquivo/{r.json()['arquivo']}"); h = b.content.decode()
    assert "attachment" in b.headers["content-disposition"] and h.count("data:image/webp;base64,") == 3 and "http" not in re.sub(r"base64,[^\"]+", "", h) and "{{" not in h
    assert [f["tipo"] for f in cli.get(f"{BASE}/exportar").json()["arquivos"]] == ["Prova do cliente"]
    pac = {"id": revisao.ler(cap / "work")["provas"][-1]["id"]}; t = codigo(resp(pac, recado="Ficou ótimo"))
    quebrado = re.sub(r"(\[kuroko:.{30})", "\\1\n", t)                                    # o e-mail quebra linha no meio do código
    assert cli.post(f"{BASE}/prova/resposta", json={"texto": quebrado}).json() == {"novos": 1, "perdidos": 0, "estado": "ajustes", "nome": "Ana"}
    assert cli.post(f"{BASE}/prova/resposta", json={"texto": t}).json()["novos"] == 0      # colou duas vezes
    q, = cli.get(BASE).json()["qc"]; assert (q["page"], q["x"], q["y"], q["origem"], q["autor"], q["estado"]) == ("002", 40.5, 12, "cliente", "Ana", "aberto")
    c = [k for k in cli.get(f"{BASE}/exportar").json()["checks"] if k["texto"] == "Cliente aprovou"]; assert c == [{"ok": False, "texto": "Cliente aprovou", "detalhe": "pediu ajustes"}]


@pytest.mark.parametrize("texto, motivo", [("", "não achei"), ("aprovado!", "não achei"), ("[kuroko:abc]", "cortado"), (codigo([1]), "formato"), (codigo({"prova": "x", "estado": "pago", "comentarios": []}), "formato"),
                                           (codigo({"prova": "outra", "estado": "aprovado", "comentarios": []}), "outro capítulo")])
def test_resposta_que_nao_serve_diz_o_motivo(cli, cap, texto, motivo):
    r = cli.post(f"{BASE}/prova/resposta", json={"texto": texto}); assert r.status_code == 400 and motivo in r.json()["detail"]
    assert "cliente" not in revisao.ler(cap / "work")


def test_comentario_acha_a_pagina_que_o_cliente_viu(cap):
    p = prova.montar(cap, "T"); paginas.arranjar(cap, ["003", "002", "001"]); paginas.arranjar(cap, ["002", "001"])      # inverteu e depois apagou a que era a 001
    r = prova.receber(cap, resp(p, comentarios=[{"id": "a", "pagina": "002", "x": 1, "y": 1, "texto": "dois"}, {"id": "b", "pagina": "003", "x": 1, "y": 1, "texto": "três"}, {"id": "c", "pagina": "001", "x": 1, "y": 1, "texto": "um"}]))
    assert r["novos"] == 2 and r["perdidos"] == 1 and {q["texto"]: q["page"] for q in revisao.ler(cap / "work")["qc"]} == {"dois": "001", "três": "002"}


def test_aprovacao_avisa_se_a_pagina_mudou_e_a_nova_prova_mostra_o_que_foi_pedido(cap):
    assert prova.situacao(cap) is None
    velha = prova.montar(cap, "T"); assert prova.situacao(cap)["estado"] == "esperando"
    prova.receber(cap, resp(velha)); revisao.alterar(cap / "work", lambda d: (d["qc"][0].update(estado="corrigido"), d["qc"].append({"id": 9, "page": "001", "x": 1, "y": 1, "texto": "nota interna", "estado": "aberto"})))
    nova = prova.montar(cap, "T"); assert nova["antigos"] == [{"page": "002", "x": 40.5, "y": 12, "texto": "Trocar “você” por “tu”", "feito": True}]      # o QC interno não vaza para o cliente
    prova.receber(cap, resp(nova, "aprovado", comentarios=[])); assert prova.situacao(cap)["estado"] == "aprovado" and prova.situacao(cap)["mudou"] == []
    prova.receber(cap, resp(velha, comentarios=[])); assert prova.situacao(cap)["estado"] == "aprovado"                   # resposta atrasada da prova velha
    f = cap / "output" / "002.png"; Image.open(f).save(f); os.utime(f, (1, 1)); assert prova.situacao(cap)["mudou"] == []      # redesenhada igual não conta
    Image.new("RGB", (400, 600), "red").save(f); assert prova.situacao(cap)["mudou"] == ["002"]


def test_link_mostra_so_a_prova(cap):
    link.LINKS["o", "cap001"] = {"codigo": "S" * 32, "pacote": prova.montar(cap, 'A <script>alert(1)</script> {{DADOS}}'), "pasta": cap, "respostas": 0, "ultima": None, "envios": []}
    c = TestClient(link.publico, base_url="https://x.trycloudflare.com"); u = "/p/" + "S" * 32
    r = c.get(u); assert r.status_code == 200 and "alert(1)</script>" not in r.text and "{{DADOS}}</h1>" in r.text
    nonce = re.search(r"'nonce-([^']+)'", r.headers["content-security-policy"])[1]; assert r.text.count("<script nonce=") == 1 and f'nonce="{nonce}"' in r.text
    assert r.headers["x-robots-tag"].startswith("noindex") and str(cap) not in r.text and c.get(u).headers["content-security-policy"] != r.headers["content-security-policy"]
    assert c.get(f"{u}/0").headers["content-type"] == "image/webp" and c.get(f"{u}/3").status_code == 404
    for x in ("/", "/p/", "/p/errado", "/p/errado/0", "/api/obras", "/api/sistema", "/static/app.js", "/docs", "/openapi.json", f"{u}/../../api/obras", f"{u}/-1", f"{u}/%2e%2e%2fbiblia.json"):
        assert c.get(x).status_code == 404, x
    manda = lambda corpo, tipo="application/json", cod=u: c.post(f"{cod}/resposta", content=corpo, headers={"Content-Type": tipo}).status_code
    ok = json.dumps(resp(link.LINKS["o", "cap001"]["pacote"]))
    assert manda(ok, "text/plain") == 415 and manda("{") == 400 and manda("[" * 100000) == 400 and manda('{"a":' + "1" * (prova.MAX_RESPOSTA + 9) + "}") == 413 and manda(ok, cod="/p/errado") == 404
    assert revisao.ler(cap / "work")["qc"] == [] and manda(ok) == 200 and len(revisao.ler(cap / "work")["qc"]) == 1
    ruim = resp(link.LINKS["o", "cap001"]["pacote"], nome="N" * 999, comentarios=[None, 3, {"id": {}, "pagina": "001", "x": "9", "y": float("1e308"), "texto": "a\x00\x1b[31m" + "z" * 5000}, {"id": "k", "pagina": "../..", "texto": "x"}])
    assert manda(json.dumps(ruim)) == 200; q = revisao.ler(cap / "work")["qc"][-1]
    assert len(q["autor"]) == 80 and len(q["texto"]) == prova.MAX_TEXTO and "\x00" not in q["texto"] and "\x1b" not in q["texto"] and (q["x"], q["y"]) == (50, 100)
    assert {manda(ok) for _ in range(link.POR_HORA)} == {200, 429}


TUNEL_FALSO = """import sys, time
print("INF Requesting new quick Tunnel on trycloudflare.com... https://api.trycloudflare.com", file=sys.stderr)
print("INF |  https://duas-palavras-aqui.trycloudflare.com  |", file=sys.stderr, flush=True)
print("INF Registered tunnel connection connIndex=0", file=sys.stderr, flush=True)
time.sleep(60)
"""


def espera(fn, s=15):
    fim = time.time() + s
    while time.time() < fim:
        if (r := fn()):
            return r
        time.sleep(.05)
    raise AssertionError("não chegou")


def test_link_liga_troca_e_encerra(cli, cap, tmp_path, monkeypatch):
    f = tmp_path / "tunel.py"; f.write_text(TUNEL_FALSO, encoding="utf-8"); monkeypatch.setenv("OPENROUTER_API_KEY", "segredo"); vistos = []
    monkeypatch.setattr(link, "disponivel", lambda: True); monkeypatch.setattr(link, "instalado", lambda: True); monkeypatch.setattr(link, "_comando", lambda porta: vistos.append(porta) or [sys.executable, str(f)])
    real = link.subprocess.Popen; amb = []; monkeypatch.setattr(link.subprocess, "Popen", lambda *a, **k: amb.append(k["env"]) or real(*a, **k))
    assert cli.post(f"{BASE}/prova/link").status_code == 200; l = espera(lambda: (x := cli.get(f"{BASE}/prova").json()["link"])["estado"] == "no ar" and x)
    assert l["url"].startswith("https://duas-palavras-aqui.trycloudflare.com/p/") and "OPENROUTER_API_KEY" not in amb[0] and "PATH" in amb[0]
    import httpx
    local = f"http://127.0.0.1:{vistos[0]}/p/" + l["url"].split("/p/")[1]; assert httpx.get(local, headers={"Host": "x.trycloudflare.com"}).status_code == 200
    antes = link.LINKS["Obra Teste", "cap001"]["pacote"]["id"]; assert cli.post(f"{BASE}/prova/link").json()["url"] == l["url"]      # atualizar mantém o endereço
    novo = link.LINKS["Obra Teste", "cap001"]["pacote"]; assert novo["id"] != antes and len(amb) == 1
    assert httpx.post(local + "/resposta", json=resp(novo)).status_code == 200 and cli.get(f"{BASE}/prova").json()["link"]["respostas"] == 1 and cli.get(BASE).json()["link"] is True
    assert cli.put("/api/obras/Obra Teste", json={"nome": "Outra"}).status_code == 200; b = BASE.replace("Obra Teste", "Outra")
    assert cli.get(f"{b}/prova").json()["link"]["url"] == l["url"] and httpx.post(local + "/resposta", json=resp(novo, "aprovado")).status_code == 200      # renomear a obra não derruba o link
    p = link.TUNEL["p"]; cli.delete(f"{b}/prova/link"); assert cli.get(f"{b}/prova").json()["link"] is None and p.poll() is not None and httpx.get(local).status_code == 404


def test_programa_do_tunel_so_entra_se_conferir(isolado, monkeypatch):
    monkeypatch.setattr(link, "_binario", lambda: ("cf", hashlib.sha256(b"certo").hexdigest())); import httpx

    class R:
        headers = {"content-length": "5"}
        def __init__(self, b): self.b = b
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_bytes(self, n): yield self.b
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: R(b"falso"))
    with pytest.raises(RuntimeError, match="não confere"):
        link._baixar()
    assert not link.instalado() and list((config.pasta_config() / "cloudflared").iterdir()) == []
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: R(b"certo")); link._baixar(); assert link.instalado()


def test_capitulo_sem_traducao_nao_gera_prova(cli, cap):
    (cap / "output" / "002.png").unlink(); assert cli.post(f"{BASE}/prova/arquivo").status_code == 409 and "provas" not in revisao.ler(cap / "work")
