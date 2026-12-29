"""Link ao vivo da prova: o cliente abre pela internet enquanto o Kuroko está aberto.

O que fica à mostra é um servidor à parte, que só conhece as provas com link: a página, as imagens e o envio da resposta,
atrás de um código secreto no endereço. O servidor do Kuroko (app.py) continua recusando quem não é da própria máquina.
O caminho até a internet é o cloudflared, da Cloudflare: baixado quando a pessoa pede, em versão travada e conferida."""
import asyncio, atexit, hashlib, hmac, json, os, platform, re, secrets, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from . import config, prova

VERSAO = "2026.12.2"
BAIXAR = f"https://github.com/cloudflare/cloudflared/releases/download/{VERSAO}/"
BINARIOS = {("win32", "amd64"): ("cloudflared-windows-amd64.exe", "6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264"),
            ("linux", "x86_64"): ("cloudflared-linux-amd64", "758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2")}
MB = 53                                # tamanho do programa no Windows
ESPERA = 45                            # segundos até desistir do endereço
POR_HORA = 60                          # respostas aceitas por link
SEGREDOS = re.compile(r"KEY|TOKEN|SECRET|PASS|AUTH", re.I)

LINKS = {}                             # (obra, cap) -> {"codigo", "pacote", "respostas", "ultima", "envios"}
TUNEL = {"estado": "", "erro": "", "pct": 0, "url": "", "p": None}
SERVIDOR = {"srv": None, "porta": 0}
TRAVA = threading.RLock()
_VEZ = threading.Lock()                # um clique por vez liga o túnel


# ------------------------------------------------------------------ o servidor que fica à mostra
def _cabecalhos(nonce=""):
    csp = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    if nonce:
        csp += f"; img-src 'self' data:; style-src 'unsafe-inline'; connect-src 'self'; script-src 'nonce-{nonce}'"
    return {"Content-Security-Policy": csp, "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}


def _achar(codigo):
    with TRAVA:
        return next(((k, v) for k, v in LINKS.items() if hmac.compare_digest(v["codigo"].encode(), codigo.encode())), (None, None))


def _nada():
    return HTMLResponse("<!DOCTYPE html><html lang=pt-BR><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Prova</title><body style='font:17px system-ui;padding:40px;text-align:center'>"
                        "Este link não está mais no ar. Peça um novo para quem te enviou.", 404, headers={**_cabecalhos(), "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


async def _ver(req):
    _, v = _achar(req.path_params["codigo"])
    if not v:
        return _nada()
    n = secrets.token_urlsafe(16); raiz = f"/p/{v['codigo']}"
    h = prova.pagina(v["pacote"], lambda k: f"{raiz}/{k}", f"{raiz}/resposta").replace("<script>", f'<script nonce="{n}">')
    return HTMLResponse(h, headers={**_cabecalhos(n), "Cache-Control": "no-store"})


async def _imagem(req):
    _, v = _achar(req.path_params["codigo"]); k = req.path_params["k"]
    if not v or k >= len(v["pacote"]["imagens"]):
        return _nada()
    tipo, b, _ = v["pacote"]["imagens"][k]
    return Response(b, media_type=tipo, headers={**_cabecalhos(), "Cache-Control": "private, max-age=3600"})


async def _resposta(req):
    chave, v = _achar(req.path_params["codigo"]); erro = lambda t, n: JSONResponse({"erro": t}, n, headers=_cabecalhos())
    if not v:
        return erro("Este link foi encerrado.", 404)
    if req.headers.get("content-type", "").split(";")[0] != "application/json":
        return erro("Formato não aceito.", 415)
    corpo = b""
    async for parte in req.stream():
        corpo += parte
        if len(corpo) > prova.MAX_RESPOSTA:
            return erro("A resposta ficou grande demais.", 413)
    with TRAVA:
        agora = time.time(); v["envios"] = [t for t in v["envios"] if agora - t < 3600]
        if len(v["envios"]) >= POR_HORA:
            return erro("Muitos envios seguidos. Tente de novo mais tarde.", 429)
        v["envios"].append(agora)
    try:
        r = await run_in_threadpool(prova.receber, v["pasta"], json.loads(corpo))
    except (ValueError, RecursionError) as e:
        return erro(str(e) if isinstance(e, prova.Invalida) else "Formato não aceito.", 400)
    with TRAVA:
        v["respostas"] += 1; v["ultima"] = r
    return JSONResponse({"ok": True}, headers=_cabecalhos())


async def _fora(req, exc):
    return _nada()

publico = Starlette(routes=[Route("/p/{codigo}", _ver), Route("/p/{codigo}/resposta", _resposta, methods=["POST"]), Route("/p/{codigo}/{k:int}", _imagem)],
                    exception_handlers={404: _fora, 405: _fora})


def _subir():
    """Liga o servidor da prova numa porta livre, só para o túnel desta máquina."""
    import uvicorn
    if SERVIDOR["srv"]:
        return SERVIDOR["porta"]
    s = socket.socket(); s.bind(("127.0.0.1", 0)); porta = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(publico, log_level="error", access_log=False, server_header=False, timeout_graceful_shutdown=1))
    threading.Thread(target=lambda: asyncio.run(srv.serve(sockets=[s])), daemon=True).start()
    fim = time.time() + 10
    while not srv.started and time.time() < fim:
        time.sleep(.02)
    SERVIDOR.update(srv=srv, porta=porta)
    return porta


# ------------------------------------------------------------------ o túnel
def _binario():
    return BINARIOS.get((sys.platform, platform.machine().lower()))


def _caminho():
    nome, _ = _binario(); return config.pasta_config() / "cloudflared" / f"{VERSAO}-{nome}"


def disponivel():
    return bool(_binario())


def instalado():
    return disponivel() and _caminho().exists()


def _baixar():
    import httpx
    nome, certo = _binario(); dest = _caminho(); dest.parent.mkdir(parents=True, exist_ok=True); soma = hashlib.sha256(); parte = dest.with_suffix(".parte")
    try:
        with httpx.stream("GET", BAIXAR + nome, follow_redirects=True, timeout=30) as r, open(parte, "wb") as f:
            r.raise_for_status(); total = int(r.headers.get("content-length") or 0); lido = 0
            for b in r.iter_bytes(1 << 18):
                f.write(b); soma.update(b); lido += len(b); TUNEL["pct"] = round(100 * lido / total) if total else 0
        if soma.hexdigest() != certo:
            raise RuntimeError("o programa baixado não confere com o oficial e foi descartado")
        parte.chmod(0o755); os.replace(parte, dest)
    finally:
        parte.unlink(missing_ok=True)


def _comando(porta):
    # um config.yml próprio e vazio: o da pessoa, se existir, é de outro túnel
    vazio = Path(tempfile.gettempdir()) / "kuroko-cloudflared.yml"; vazio.write_text("{}\n", encoding="utf-8")
    return [str(_caminho()), "tunnel", "--no-autoupdate", "--config", str(vazio), "--url", f"http://127.0.0.1:{porta}"]


def _ligar_tunel(porta):
    env = {k: v for k, v in os.environ.items() if not SEGREDOS.search(k) and not k.startswith("TUNNEL_")}
    p = subprocess.Popen(_comando(porta), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env, text=True, encoding="utf-8", errors="replace", **config.SEM_TERMINAL)
    TUNEL["p"] = p; achou = {"url": "", "no_ar": False}

    def ouvir():
        for linha in p.stderr:                              # ler até o fim: com o cano cheio, o programa trava
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", linha)
            if m and "api." not in m[0]:
                achou["url"] = m[0]
            achou["no_ar"] = achou["no_ar"] or "Registered tunnel connection" in linha
        p.wait()
        if TUNEL["p"] is p and TUNEL["estado"] == "no ar":
            TUNEL.update(estado="erro", erro="o link caiu. Crie de novo", url="", p=None)
    threading.Thread(target=ouvir, daemon=True).start(); fim = time.time() + ESPERA
    while time.time() < fim and p.poll() is None and TUNEL["p"] is p:
        if achou["url"] and achou["no_ar"]:
            return achou["url"]
        time.sleep(.1)
    _matar(p); raise RuntimeError("não consegui abrir o link. Veja a internet ou o firewall, ou mande o arquivo")


def _matar(p):
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()


def _preparar():
    with _VEZ:
        if TUNEL["estado"] == "no ar" or not LINKS:
            return
        try:
            porta = _subir()
            if not instalado():
                TUNEL.update(estado="baixando", erro="", pct=0); _baixar()
            TUNEL.update(estado="ligando", erro=""); url = _ligar_tunel(porta)
            with TRAVA:
                if LINKS:
                    TUNEL.update(estado="no ar", url=url); return
            desligar()                                      # a pessoa encerrou enquanto ligava
        except Exception as e:
            if LINKS:
                TUNEL.update(estado="erro", erro=str(e) if isinstance(e, RuntimeError) else "não consegui baixar o programa do link. Veja a internet", url="", p=None)


# ------------------------------------------------------------------ o que as telas usam
def criar(obra, cap, pasta, pacote):
    """Põe a prova no link do capítulo. Se já existe um link, o endereço continua o mesmo e o conteúdo é trocado."""
    with TRAVA:
        v = LINKS.get((obra, cap)) or {"codigo": secrets.token_urlsafe(24), "respostas": 0, "ultima": None, "envios": []}
        LINKS[obra, cap] = {**v, "pacote": pacote, "pasta": Path(pasta)}
        if TUNEL["estado"] in ("", "erro"):
            TUNEL.update(estado="ligando", erro="")
    threading.Thread(target=_preparar, daemon=True).start()
    return estado(obra, cap)


def estado(obra, cap):
    with TRAVA:
        v = LINKS.get((obra, cap))
        return v and {"estado": TUNEL["estado"], "erro": TUNEL["erro"], "pct": TUNEL["pct"], "respostas": v["respostas"], "ultima": v["ultima"],
                      "url": f"{TUNEL['url']}/p/{v['codigo']}" if TUNEL["url"] else ""}


def encerrar(obra, cap=None):
    """Tira do ar o link do capítulo, ou os da obra toda. Sem nenhum link, o túnel é desligado."""
    with TRAVA:
        for k in [k for k in LINKS if k[0] == obra and cap in (None, k[1])]:
            del LINKS[k]
        sobrou = bool(LINKS)
    if not sobrou:
        desligar()


def renomear(velha, nova, pasta):
    """A obra mudou de nome e de pasta: o link continua valendo."""
    with TRAVA:
        for k in [k for k in LINKS if k[0] == velha]:
            v = LINKS.pop(k); LINKS[nova, k[1]] = {**v, "pasta": Path(pasta) / "capitulos" / k[1]}


def desligar():
    with TRAVA:
        p = TUNEL["p"]; TUNEL.update(estado="", erro="", url="", p=None)
    _matar(p)


atexit.register(desligar)
