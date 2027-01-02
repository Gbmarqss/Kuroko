"""Interface do Kuroko: servidor local + editor no navegador.

    python -m kuroko serve            # abre http://127.0.0.1:8765

Só escuta em 127.0.0.1 (nada fica exposto na rede). A biblioteca é a mesma do kuroko.batch:
<biblioteca>/<Obra>/{biblia.json, capitulos/capNNN/{input,work,output}, *.cbz, *prova.pdf}
"""
import asyncio, importlib, importlib.util, io, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, traceback, zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import atualizar, auditoria, config, custo, duvidas, edicao, entrega, fila, importar, licenca, limites, link, memoria, paginas, prova, registro, revisao, roteiro, servicos, tira
from .documento import PAGINA, TIRA, Documento, abrir_rgb, gravar, guardar_png
from .lang import ROTULO
from .fila import ESTUDIO, JOBS, Job
from .batch import safe, chap_label

WEB = Path(__file__).resolve().parent / "web"
FONTS = Path(__file__).resolve().parent / "fonts"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
PROVEDORES = ["anthropic", "claude-code", "codex", "gemini", "openrouter", "local", "manual", "antigravity", *servicos.SERVICOS]

app = FastAPI(title="Kuroko", docs_url=None, redoc_url=None)


class _Tela(StaticFiles):
    """Os arquivos da interface. Sem dizer nada sobre cache, o navegador guarda a tela velha depois de uma atualização."""
    def file_response(self, *a, **k):
        r = super().file_response(*a, **k); r.headers["Cache-Control"] = "no-cache"; return r


app.mount(f"/static/{config.versao()}", _Tela(directory=WEB), name="versao")      # o endereço muda com a versão: o que ficou guardado não serve mais
app.mount("/static", _Tela(directory=WEB), name="static")
PORTA = {"n": 8765}
VIVOS = {"n": 0, "janela": False, "sair": None, "tema": None}          # janelas abertas; janela = rodando como programa instalado (janela.py)
JAPONES = {"estado": "", "linha": ""}


@app.middleware("http")
async def so_local(request: Request, call_next):
    """Bloqueia DNS rebinding e pedidos de outros sites: só aceita host local."""
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"erro": "acesso só pela própria máquina"}, status_code=403)
    origem = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origem and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origem):
        return JSONResponse({"erro": "origem não permitida"}, status_code=403)
    t = time.perf_counter(); rota = request.url.path
    try:
        r = await call_next(request)
    except Exception as e:                      # falha nossa, não recusa: fica registrada e a tela recebe uma frase
        registro.anotar("interface", f"{request.method} {rota}: {type(e).__name__}: {e}", traceback.format_exc())
        return JSONResponse({"erro": "Algo deu errado. O detalhe ficou no registro de erros."}, status_code=500)
    if rota.startswith("/api/") and rota not in ("/api/auditoria", "/api/vivo"):
        auditoria.TEMPOS.append((rota, (time.perf_counter() - t) * 1000))
    return r


# ------------------------------------------------------------------ caminhos
def lib() -> Path:
    return config.biblioteca()


def _dentro(p: Path, raiz: Path) -> Path:
    p = p.resolve()
    if raiz.resolve() not in (p, *p.parents):
        raise HTTPException(400, "caminho inválido")
    return p


def pasta_obra(obra: str) -> Path:
    p = _dentro(lib() / safe(obra), lib())
    if not (p / "biblia.json").exists():
        raise HTTPException(404, "obra não encontrada")
    return p


def pasta_cap(obra: str, cap: str) -> Path:
    if not re.fullmatch(r"cap\d+(\.\d+)?", cap):
        raise HTTPException(400, "capítulo inválido")
    p = _dentro(pasta_obra(obra) / "capitulos" / cap, lib())
    if not p.exists():
        raise HTTPException(404, "capítulo não encontrado")
    return p


def _json(p: Path, padrao=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return padrao


# ------------------------------------------------------------------ sistema e provedores
_LOCAL = {"modelos": None}


def _ping_local():
    import httpx, socket
    from urllib.parse import urlsplit
    url = os.environ.get("MANGA_LOCAL_URL", "http://127.0.0.1:11434/v1").rstrip("/") + "/models"
    try:
        u = urlsplit(url)
        if u.hostname in ("127.0.0.1", "localhost"):       # o Windows insiste uns 2 s numa porta fechada
            socket.create_connection((u.hostname, u.port or 80), timeout=.5).close()
        r = httpx.get(url, timeout=1.5)
        return [m.get("id") for m in r.json().get("data", [])][:12]
    except Exception:
        return None


def estado_provedores(conferir=False):
    """conferir=False responde na hora com o que já se sabe; True abre os programas e procura o LLM local (pode levar segundos)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import provedores as pv
    config.aplicar_env()
    if conferir:
        with ThreadPoolExecutor(4) as ex:
            local = ex.submit(_ping_local); cc, cx, ag = ex.map(pv.versao, ("claude", "codex", "agy")); _LOCAL["modelos"] = local.result()
    else:
        cc, cx, ag = (("instalado" if v == "" else v) for v in (pv.versao(n, False) for n in ("claude", "codex", "agy")))
    loc = _LOCAL["modelos"]
    tem = lambda var: bool(os.environ.get(var)) and not os.environ[var].startswith("dummy")
    meus = config.ler_cfg().get("modelos") or {}
    por_chave = [{"id": i, "nome": servicos.SERVICOS[i][0], "tipo": "chave", "servico": True, "pronto": tem(servicos.VAR[i]) and bool(meus.get(i)),
                  "detalhe": v.get("url") or "chave guardada"} for i, v in servicos.configurados().items()]
    return [{**p, "paga": custo.TIPO.get(p["id"]) == "api"} for p in [
        {"id": "codex", "nome": "ChatGPT (Codex CLI)", "tipo": "login", "pronto": bool(cx), "detalhe": cx or "instale o Codex e rode `codex login`",
         "nota": "Usa o plano do ChatGPT pelo programa oficial da OpenAI."},
        {"id": "claude-code", "nome": "Claude (Claude Code)", "tipo": "login", "pronto": bool(cc), "experimental": True,
         "detalhe": cc or "instale o Claude Code e rode `claude` para entrar",
         "nota": "Usa o limite do seu plano pelo programa oficial, sem abrir janela."},
        {"id": "antigravity", "nome": "Gemini (Antigravity CLI)", "tipo": "login", "pronto": bool(ag),
         "detalhe": ag or "instale o Antigravity CLI e rode `agy login`",
         "nota": "Usa a conta Google pelo programa oficial. Não envia imagens (usa a 2ª leitura do OCR)."},
        {"id": "openrouter", "nome": "OpenRouter", "tipo": "oauth", "pronto": tem("OPENROUTER_API_KEY"),
         "detalhe": "conectado" if tem("OPENROUTER_API_KEY") else "entre pelo navegador ou cole a sua chave", "nota": "Usa os créditos da sua conta."},
        {"id": "gemini", "nome": "Gemini (AI Studio)", "tipo": "chave", "pronto": tem("GEMINI_API_KEY"),
         "detalhe": "chave guardada" if tem("GEMINI_API_KEY") else "chave grátis em aistudio.google.com/apikey"},
        {"id": "local", "nome": "LLM local (Ollama, LM Studio)", "tipo": "local", "pronto": loc is not None,
         "detalhe": ", ".join(m for m in (loc or []) if m) or ("servidor não encontrado" if loc is None else "sem modelos")},
        {"id": "manual", "nome": "Claude Code via MCP (você conduz)", "tipo": "mcp", "pronto": True,
         "detalhe": "os blocos ficam pendentes; no Claude Code peça \"traduza os pendentes do Kuroko\"",
         "nota": "Uso normal da sua assinatura Claude: é você quem roda o Claude Code."},
        {"id": "anthropic", "nome": "Claude API (chave)", "tipo": "chave", "pronto": tem("ANTHROPIC_API_KEY"),
         "detalhe": "chave guardada" if tem("ANTHROPIC_API_KEY") else "chave do Console da Anthropic"}, *por_chave,
    ]]


def _proxima_ia(job):
    """A IA que assume quando a cota acaba: pronta, permitida em Ajustes e que respondeu a uma fala de teste.
    As que cobram por uso só entram se a pessoa marcou."""
    ias = (config.ler_cfg().get("limite") or {}).get("ias")
    for p in estado_provedores(conferir=True):
        i = p["id"]
        if not p["pronto"] or i in ("manual", job.provider) or fila.ESGOTADAS.get(i, 0) > time.time() or (i == "local" and not any(_LOCAL["modelos"] or [])):
            continue
        if i not in ias if ias is not None else custo.TIPO.get(i) == "api":
            continue
        job.log.append(f"Conferindo se {limites.NOME[i]} responde")
        try:
            ESTUDIO.pedir("testar_ia", provedor=i); return i
        except RuntimeError as e:               # instalada, mas sem login ou também sem cota
            fila.ESGOTADAS[i] = time.time() + 600; registro.anotar("IA", f"{limites.NOME[i]} não pôde assumir: {e}", nivel="aviso")


fila.PROXIMA = _proxima_ia


@app.get("/api/sistema")
def sistema(conferir: bool = False):
    from . import device as dv
    cand = dv.candidatos()
    cfg = config.ler_cfg(); provs = estado_provedores(conferir)
    return {"biblioteca": str(lib()), "dispositivo": os.environ.get("MANGA_DEVICE", "auto"),
            "aceleradores": [{"id": p, "nome": dv.NOME.get(p, p)} for p in cand],
            "gpu": any(p != "CPUExecutionProvider" for p in cand),
            "provedores": provs, "servicos": [{"id": i, "nome": n, "pagina": p} for i, (n, _, p) in servicos.SERVICOS.items()], "provedor_padrao": cfg.get("provedor") or next((p["id"] for p in provs if p["pronto"]), "codex"),
            "imagens": cfg.get("imagens") or "auto", "modelos": cfg.get("modelos") or {}, "limite": {"acao": "perguntar", "ias": None, **(cfg.get("limite") or {})}, "pasta_exportar": cfg.get("pasta_exportar") or "", "versao": config.versao(), "escolhido": cfg.get("dispositivo") or "auto", "fixo": "MANGA_DEVICE" in os.environ,
            "mcp": f'claude mcp add kuroko -- "{config.python()}" -m kuroko.mcp'}


@app.get("/api/app")
def sobre():
    return {"kuroko": config.versao(), "janela": VIVOS["janela"], "vivos": VIVOS["n"]}


@app.get("/api/vivo")
async def vivo():
    """Fica aberto enquanto a janela existir: é assim que o programa sabe a hora de encerrar."""
    async def sinal():
        VIVOS["n"] += 1
        try:
            while True:
                yield ": ok\n\n"
                await asyncio.sleep(5)
        finally:
            VIVOS["n"] -= 1
    return StreamingResponse(sinal(), media_type="text/event-stream")


@app.post("/api/janela")
def abrir_janela():
    from . import janela
    janela.abrir(f"http://127.0.0.1:{PORTA['n']}/"); return {"ok": True}


@app.post("/api/medir")
def medir():
    return _estudio("medir")


@app.post("/api/ia/{provedor}/testar")
def testar_ia(provedor: str):
    if provedor not in PROVEDORES or provedor == "manual":
        raise HTTPException(400, "provedor inválido")
    return _estudio("testar_ia", provedor=provedor)


@app.get("/api/japones")
def japones():
    importlib.invalidate_caches()
    return {**JAPONES, "instalado": importlib.util.find_spec("manga_ocr") is not None}


@app.post("/api/japones")
def instalar_japones():
    """O leitor de japonês (manga-ocr) usa o PyTorch, grande demais para vir junto."""
    if JAPONES["estado"] == "instalando":
        return japones()
    JAPONES.update(estado="instalando", linha="Começando...")

    def rodar():
        ult = ""
        try:
            p = subprocess.Popen(config.instalar_japones(),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **config.SEM_TERMINAL)
            for l in p.stdout:
                if l.strip():
                    ult = l.strip(); print(f"[japonês] {ult}")
                    JAPONES["linha"] = ult[:160]
            JAPONES.update({"estado": "", "linha": ""} if p.wait() == 0 else {"estado": "erro", "linha": ult[:300]})
        except OSError as e:
            JAPONES.update(estado="erro", linha=str(e))
    threading.Thread(target=rodar, daemon=True).start()
    return japones()


def ocupado():
    """Há tradução, desenho ou instalação em andamento."""
    return any(j.estado in fila.ATIVOS for j in list(JOBS.values())) or ESTUDIO.vez.locked() or JAPONES["estado"] == "instalando"


@app.get("/api/atualizacao")
def ver_atualizacao(agora: bool = False):
    if not agora:
        return atualizar.estado()
    try:
        return atualizar.consultar(True)
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.post("/api/atualizacao/baixar")
def baixar_atualizacao():
    try:
        return atualizar.baixar()
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.post("/api/atualizacao/instalar")
def instalar_atualizacao():
    if not VIVOS["sair"]:
        raise HTTPException(409, "feche o Kuroko e abra pelo atalho para atualizar")
    if ocupado():
        raise HTTPException(409, "espere a tradução terminar para atualizar")
    try:
        atualizar.instalar(japones()["instalado"])
    except (RuntimeError, OSError) as e:
        raise HTTPException(409, str(e))
    threading.Timer(.7, VIVOS["sair"]).start()              # a resposta chega antes na tela
    return {"ok": True}


# ------------------------------------------------------------------ licença do Pro
def _pro(recurso: str):
    if not licenca.estado()["liberado"]:
        raise HTTPException(402, f"{licenca.PRO[recurso]} faz parte do Kuroko Pro")


@app.get("/api/licenca")
def ver_licenca():
    return licenca.estado()


@app.post("/api/licenca")
def ativar_licenca(d: dict = Body(...)):
    try:
        return licenca.ativar(str(d.get("chave") or ""))
    except licenca.Invalida as e:
        raise HTTPException(400, str(e))


@app.delete("/api/licenca")
def remover_licenca():
    return licenca.remover()


PREFS = {"vista_rev": ("ultima", "trad", "lado", "orig"), "vista": ("ultima", "trad", "lado", "orig"), "abrir": ("ultimo", "trad", "rev", "let", "qc"),
         "interface": ("90", "100", "110", "125", "150"), "caixas": ("sim", "nao"), "tipos": ("cbz", "pdf", "png")}


def _prefs(d):
    """Só o que a tela de Ajustes conhece. tipos = o que vai para a pasta ao exportar."""
    out = {}
    for k, v in d.items():
        if k not in PREFS or not (set(v) <= set(PREFS[k]) and v if k == "tipos" and isinstance(v, list) else k != "tipos" and v in PREFS[k]):
            raise HTTPException(400, f"preferência inválida: {k}")
        out[k] = v
    return out


def _pasta(caminho):
    try:
        return entrega.conferir(caminho)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/prefs")
def prefs():
    return config.ler_cfg().get("prefs") or {}


@app.get("/api/uso/{prov}")
def uso(prov: str, agora: bool = False):
    """Quanto do limite do plano já foi. Pergunta pelo caminho oficial do provedor, sem gastar a cota."""
    config.aplicar_env()
    return {k: v for k, v in limites.uso(prov, agora).items() if k != "velho"}


@app.get("/api/modelos/{prov}")
def modelos_de(prov: str):
    if prov == "local":
        return {"modelos": [{"id": m, "nome": m} for m in _ping_local() or [] if m], "erro": ""}
    config.aplicar_env()
    return limites.modelos(prov)


@app.post("/api/config")
async def salvar_config(req: Request):
    d = await req.json()
    ok = {k: d[k] for k in ("provedor", "biblioteca", "tema", "papel", "dispositivo", "atualizar", "imagens") if k in d}
    if ok.get("dispositivo") not in (None, "auto", "cpu", "cuda", "dml", "coreml", "rocm"):
        raise HTTPException(400, "dispositivo inválido")
    if ok.get("imagens") not in (None, "auto", "nunca"):
        raise HTTPException(400, "opção de imagem inválida")
    if "modelo" in d:                           # {"provedor", "id"}; id vazio = automático
        m = d["modelo"]; prov, mid = m.get("provedor"), str(m.get("id") or "").strip()
        if prov not in limites.VARIAVEIS or (mid and not limites.MODELO.fullmatch(mid)):
            raise HTTPException(400, "modelo inválido")
        ok["modelos"] = {**(config.ler_cfg().get("modelos") or {}), prov: mid}
    if "limite" in d:                           # quando a cota acaba: {"acao", "ias": permitidas na troca automática}
        m = d["limite"]; ias = m.get("ias")
        if m.get("acao") not in ("perguntar", "esperar", "trocar") or not (ias is None or isinstance(ias, list) and set(ias) <= set(PROVEDORES) - {"manual"}):
            raise HTTPException(400, "opção de limite inválida")
        ok["limite"] = {"acao": m["acao"], "ias": ias}
    if "pasta_exportar" in d:
        ok["pasta_exportar"] = str(await run_in_threadpool(_pasta, d["pasta_exportar"])) if d["pasta_exportar"] else ""
    if "prefs" in d:
        ok["prefs"] = {**(config.ler_cfg().get("prefs") or {}), **_prefs(d["prefs"])}
    if "tema" in ok and ok["tema"] not in ("claro", "escuro"):
        raise HTTPException(400, "tema inválido")
    if VIVOS["tema"] and "tema" in ok:
        VIVOS["tema"](ok["tema"])
    return config.salvar_cfg(**ok)


@app.post("/api/chaves")
async def guardar_chave(req: Request):
    d = await req.json()
    if d.get("nome") not in config.CHAVES or not str(d.get("valor", "")).strip():
        raise HTTPException(400, "chave inválida")
    onde = config.guardar(d["nome"], d["valor"].strip())
    os.environ[config.CHAVES[d["nome"]]] = d["valor"].strip()
    return {"ok": True, "onde": "cofre do sistema" if onde == "cofre do sistema" else "arquivo local protegido"}


@app.delete("/api/chaves/{nome}")
def apagar_chave(nome: str):
    if nome not in config.CHAVES:
        raise HTTPException(400, "chave inválida")
    config.apagar(nome); os.environ.pop(config.CHAVES[nome], None)
    return {"ok": True}


def _servico(d):
    """(id, endereço, chave) do que a pessoa digitou. Sem chave nova, vale a guardada, e só para o mesmo endereço."""
    sid = d.get("id"); tem = servicos.configurados().get(sid)
    if sid not in servicos.SERVICOS:
        raise HTTPException(400, "serviço inválido")
    config.aplicar_env()
    try:
        url = servicos.conferir_url(d.get("url")) if sid == "outra" else servicos.SERVICOS[sid][1]
        if str(d.get("chave") or "").strip():
            return sid, url, servicos.conferir_chave(d["chave"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    if tem is not None and os.environ.get(servicos.VAR[sid]) and (sid != "outra" or tem.get("url") == url):
        return sid, url, os.environ[servicos.VAR[sid]]
    if sid == "outra":
        return sid, url, servicos.SEM_CHAVE
    raise HTTPException(400, "cole a chave")


@app.post("/api/servicos/modelos")
def modelos_do_servico(d: dict = Body(...)):
    """A lista de modelos antes de guardar qualquer coisa."""
    sid, url, chave = _servico(d)
    try:
        return {"modelos": [m for m in servicos.listar(sid, url, chave) if limites.MODELO.fullmatch(m)], "erro": ""}
    except Exception as e:
        return {"modelos": [], "erro": registro.limpo(" ".join(str(e).replace(chave, "***").split())[:300]) or type(e).__name__}


@app.post("/api/servicos")
def guardar_servico(d: dict = Body(...)):
    sid, url, chave = _servico(d); modelo = str(d.get("modelo") or "").strip()
    if not limites.MODELO.fullmatch(modelo):
        raise HTTPException(400, "escolha o modelo")
    onde = config.guardar(sid, chave); os.environ[servicos.VAR[sid]] = chave; cfg = config.ler_cfg()
    config.salvar_cfg(servicos={**(cfg.get("servicos") or {}), sid: {"url": url} if sid == "outra" else {}}, modelos={**(cfg.get("modelos") or {}), sid: modelo})
    limites._MEMO.pop("m:" + sid, None); fila.ESGOTADAS.pop(sid, None)
    return {"ok": True, "onde": "cofre do sistema" if onde == "cofre do sistema" else "arquivo local protegido"}


@app.delete("/api/servicos/{sid}")
def apagar_servico(sid: str):
    if sid not in servicos.SERVICOS:
        raise HTTPException(400, "serviço inválido")
    config.apagar(sid); os.environ.pop(servicos.VAR[sid], None); cfg = config.ler_cfg()
    novo = {"servicos": {k: v for k, v in (cfg.get("servicos") or {}).items() if k != sid}, "modelos": {k: v for k, v in (cfg.get("modelos") or {}).items() if k != sid}}
    config.salvar_cfg(**novo, **({"provedor": None} if cfg.get("provedor") == sid else {}))
    return {"ok": True}


_PKCE = {}


@app.get("/api/login/openrouter")
def login_openrouter():
    from . import login
    verifier, challenge = login.pkce()
    estado = secrets.token_urlsafe(16); _PKCE[estado] = verifier
    cb = f"http://localhost:{PORTA['n']}/api/login/openrouter/callback?estado={estado}"
    return RedirectResponse(login.url_login(cb, challenge))


@app.get("/api/login/openrouter/callback")
def login_openrouter_cb(code: str = "", estado: str = ""):
    from . import login
    verifier = _PKCE.pop(estado, None)
    if not (code and verifier):
        return HTMLResponse("<p>Login cancelado ou expirado. Volte ao Kuroko e tente de novo.</p>", 400)
    chave = login.trocar_codigo(code, verifier)
    config.guardar("openrouter", chave); os.environ["OPENROUTER_API_KEY"] = chave
    return HTMLResponse("<!DOCTYPE html><html lang=pt-BR><meta charset=utf-8><title>Kuroko</title><body style='font:16px system-ui;padding:40px'>"
                        "<h1>OpenRouter conectado</h1><p>Pode fechar esta aba e voltar ao Kuroko.</p>")


@app.get("/api/fontes")
def fontes():
    return sorted(f.name for f in FONTS.glob("*.ttf"))


@app.get("/api/fontes/{nome}")
def fonte(nome: str):
    """O arquivo da fonte, para a lista mostrar cada uma com a própria letra."""
    if nome not in fontes():
        raise HTTPException(404, "fonte não encontrada")
    return FileResponse(FONTS / nome, headers={"Cache-Control": "max-age=604800"})


# ------------------------------------------------------------------ obras e capítulos
@lru_cache(1024)
def _contar_fila(cdir, _quando):
    return sum(i["conferir"] for p in _paginas(cdir, _json(cdir.parents[1] / "biblia.json", {}), lidas=True) for i in p["itens"])


def _para_conferir(cdir: Path):
    """Quantos textos estão na fila de revisão. Só relê o capítulo se algo mudou: a tela da obra pergunta por todos eles."""
    w = cdir / "work"; arqs = (cdir / "input", w, w / "traducao.json", w / "revisao.json", cdir / "output" / "relatorio.json", cdir.parents[1] / "biblia.json")
    return _contar_fila(cdir, tuple(a.stat().st_mtime_ns if a.exists() else 0 for a in arqs))


def _resumo_cap(cdir: Path):
    pags = sorted(p for p in (cdir / "input").glob("*") if p.suffix.lower() in IMG_EXT)
    rel = _json(cdir / "output" / "relatorio.json", {})
    itens = [r for r in rel.get("items", []) if "id" in r]
    rev = revisao.ler(cdir / "work")
    pend = list((cdir / "work").glob("pendente_*.json"))
    abertos = sum(1 for q in rev["qc"] if q.get("estado") != "verificado")
    aprov = sum(1 for v in rev["paginas"].values() if v.get("aprovada"))
    revisar = _para_conferir(cdir)
    if not itens:
        etapa = "novo"
    elif pend:
        etapa = "pendente"
    elif aprov and aprov >= len(pags):
        etapa = "aprovado"
    elif revisar or abertos:
        etapa = "revisão"
    else:
        etapa = "pronto"
    return {"id": cdir.name, "numero": cdir.name[3:], "paginas": len(pags), "textos": len(itens),
            "revisar": revisar, "pendentes": len(pend), "qc_abertos": abertos, "aprovadas": aprov, "etapa": etapa,
            "alterado": max((p.stat().st_mtime for p in [cdir, *(cdir / "output").glob("*")] if p.exists()), default=0)}


def _capa(root):
    """Endereço da capa: a primeira página do primeiro capítulo (traduzida, se já houver). O v muda quando a imagem muda."""
    for c in sorted((root / "capitulos").glob("cap*"), key=lambda c: float(c.name[3:] or 0)):
        if f := next((f for f in sorted((c / "input").glob("*")) if f.suffix.lower() in IMG_EXT), None):
            s = c / "output" / f"{f.stem}.png"; f = s if s.exists() else f
            return f"/api/obras/{quote(root.name)}/cap/{c.name}/img/capa/{f.stem}.png?v={f.stat().st_mtime_ns}"
    return ""


@app.get("/api/obras")
def obras():
    out = []
    for b in sorted(lib().glob("*/biblia.json")):
        bib = _json(b, {}); caps = sorted((b.parent / "capitulos").glob("cap*"))
        out.append({"id": b.parent.name, "nome": bib.get("series", b.parent.name), "lang": bib.get("lang", "en"),
                    "to": bib.get("lang_dst", "pt-br"), "capitulos": len(caps), "capa": _capa(b.parent),
                    "alterado": max([b.stat().st_mtime] + [c.stat().st_mtime for c in caps])})
    return sorted(out, key=lambda o: -o["alterado"])


@app.post("/api/obras")
async def criar_obra(req: Request):
    d = await req.json(); nome = (d.get("nome") or "").strip()
    if not safe(nome):
        raise HTTPException(400, "dê um nome à obra")
    root = _dentro(lib() / safe(nome), lib()); root.mkdir(parents=True, exist_ok=True)
    bp = root / "biblia.json"
    bib = _json(bp, {}) or {"series": nome}
    bib.update({k: d[k] for k in ("lang", "leitura") if d.get(k)})
    if d.get("to"):
        bib["lang_dst"] = d["to"]
    if d.get("credito"):
        bib["credito"] = d["credito"]
    if d.get("formato") in (PAGINA, TIRA):
        bib["formato"] = d["formato"]
    bp.write_text(json.dumps(bib, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"id": root.name}


@app.post("/api/importar/plano")
def plano_importar(d: dict = Body(...)):
    """Pelos nomes escolhidos, quais obras e capítulos são. Nada é criado. "estante": o que já existe, para achar repetidos."""
    cs = d.get("caminhos")
    if not isinstance(cs, list) or not all(isinstance(c, str) for c in cs):
        raise HTTPException(400, "pedido inválido")
    est = [{"id": b.parent.name, "nome": _json(b, {}).get("series", b.parent.name), "numeros": [c.name[3:] for c in (b.parent / "capitulos").glob("cap*")]}
           for b in sorted(lib().glob("*/biblia.json"))]
    return {**importar.planejar(cs), "estante": est}


@app.get("/api/obras/{obra}")
def obra(obra: str):
    root = pasta_obra(obra); bib = _json(root / "biblia.json", {})
    caps = sorted((root / "capitulos").glob("cap*"), key=lambda c: float(c.name[3:] or 0))
    return {"id": root.name, "nome": bib.get("series", root.name), "lang": bib.get("lang", "en"),
            "to": bib.get("lang_dst", "pt-br"), "leitura": bib.get("leitura"), "credito": bib.get("credito", ""), "formato": bib.get("formato", PAGINA),
            "glossario": bib.get("glossary", []), "estilo": bib.get("estilo", {}), "pasta_exportar": bib.get("pasta_exportar", ""), "destino": str(entrega.destino(root, bib) or ""), "capa": _capa(root), "correcoes": len(memoria.correcoes(root / "capitulos" / "cap" / "work", 0)), "capitulos": [_resumo_cap(c) for c in caps],
            "jobs": [j.info() for j in JOBS.values() if j.obra == root.name][-10:]}


def _livre(obra, cap=None):
    """Recusa mudanças de estrutura enquanto uma tarefa usa os mesmos arquivos."""
    if fila.ocupado(pasta_obra(obra).name, cap):
        raise HTTPException(409, "há uma tarefa rodando ou na fila com " + ("este capítulo" if cap else "esta obra") + ": espere terminar ou cancele")


@app.put("/api/obras/{obra}")
def renomear_obra(obra: str, d: dict = Body(...)):
    """Muda o nome da obra, da pasta e dos arquivos já gerados."""
    root = pasta_obra(obra); nome = str(d.get("nome") or "").strip(); pasta = safe(nome)
    if not pasta:
        raise HTTPException(400, "dê um nome à obra")
    _livre(obra); nova = _dentro(lib() / pasta, lib()); bib = _json(root / "biblia.json", {}); velho = safe(bib.get("series", root.name))
    if nova.exists() and not nova.samefile(root):
        raise HTTPException(409, "já existe uma obra com esse nome")
    with ESTUDIO.vez:
        try:
            if nova.name != root.name:
                os.replace(root, nova)
        except OSError:
            raise HTTPException(409, "a pasta da obra está em uso por outro programa; feche-o e tente de novo")
        bib["series"] = nome; gravar(nova / "biblia.json", json.dumps(bib, ensure_ascii=False, indent=1))
        for f in list(nova.iterdir()):
            if f.suffix in (".cbz", ".pdf", ".zip", ".html") and f.name.startswith(f"{velho} - Cap. ") and pasta != velho:
                os.replace(f, nova / (pasta + f.name[len(velho):]))
        for c in (nova / "capitulos").glob("cap*"):
            paginas.marcar(c)                   # o nome também está dentro do CBZ
    fila.renomear(root.name, nova.name, nome); link.renomear(root.name, nova.name, nova)
    return {"id": nova.name}


@app.delete("/api/obras/{obra}")
def apagar_obra(obra: str):
    root = pasta_obra(obra); _livre(obra)
    if root == lib().resolve():
        raise HTTPException(400, "caminho inválido")
    link.encerrar(root.name)
    with ESTUDIO.vez:
        shutil.rmtree(root)
    return {"ok": True}


@app.put("/api/obras/{obra}/formato")
async def mudar_formato(obra: str, req: Request):
    """Vale para os capítulos ainda não lidos; os já traduzidos ficam como estão."""
    bp = pasta_obra(obra) / "biblia.json"; bib = _json(bp, {}); f = (await req.json()).get("formato")
    if f not in (PAGINA, TIRA):
        raise HTTPException(400, "formato inválido")
    bib["formato"] = f; gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1))
    return {"formato": f}


@app.put("/api/obras/{obra}/glossario")
async def salvar_glossario(obra: str, req: Request):
    root = pasta_obra(obra); bp = root / "biblia.json"; bib = _json(bp, {})
    bib["glossary"] = [g for g in (await req.json()) if g.get("term")]
    bp.write_text(json.dumps(bib, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True}


@app.put("/api/obras/{obra}/estilo")
def salvar_estilo(obra: str, d: dict = Body(...)):
    """Vale para o que a IA traduzir daqui para a frente."""
    bp = pasta_obra(obra) / "biblia.json"; bib = _json(bp, {}); bib["estilo"] = _tentar(memoria.conferir_estilo, d)
    gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1))
    return bib["estilo"]


@app.get("/api/obras/{obra}/correcoes")
def ver_correcoes(obra: str):
    """O que vai para a IA como exemplo do jeito da pessoa."""
    return [{"original": o, "ia": i, "voce": v} for o, i, v in reversed(memoria.correcoes(pasta_obra(obra) / "capitulos" / "cap" / "work"))]


@app.post("/api/obras/{obra}/glossario/termo")
def mudar_termo(obra: str, d: dict = Body(...)):
    """Muda a tradução de um termo no glossário e, se a pessoa quiser, nos textos já traduzidos da obra.
    Sem "aplicar", só mostra onde a forma antiga ainda está. "textos" = [[capítulo, página, id]] escolhidos."""
    root = pasta_obra(obra); bp = root / "biblia.json"; bib = _json(bp, {})
    term, de, para = (" ".join(str(d.get(k) or "").split()) for k in ("term", "de", "para"))
    if not term or not para:
        raise HTTPException(400, "preencha o termo e a tradução")
    achados = []
    for c in sorted((root / "capitulos").glob("cap*"), key=lambda c: float(c.name[3:] or 0)) if de else []:
        achados += [{"cap": c.name, **m} for m in memoria.trocas(_paginas(c, bib), term, de, para)]
    if not d.get("aplicar"):
        return {"textos": achados}
    querem = {tuple(t) for t in d.get("textos", [])}; achados = [m for m in achados if (m["cap"], m["pagina"], m["id"]) in querem]
    bib = _json(bp, {}); bib["glossary"] = memoria.por_termo(bib.get("glossary", []), term, para); gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1)); jobs = []
    for c in dict.fromkeys(m["cap"] for m in achados):
        pags = roteiro.aplicar(root / "capitulos" / c / "work", [m for m in achados if m["cap"] == c], _autor(), f"termo “{term}”")
        jobs.append(fila.enfileirar(Job(root.name, _serie(root), [c], sistema()["provedor_padrao"], True, pags, tipo="redesenhar")))
    return {"textos": achados, "glossario": bib["glossary"], "jobs": jobs}


@app.post("/api/obras/{obra}/estimar")
def estimar(obra: str, d: dict = Body(...)):
    caps = [c for c in d.get("capitulos", []) if re.fullmatch(r"cap\d+(\.\d+)?", str(c))]
    return custo.estimar(lib(), [pasta_cap(obra, c) for c in caps], d.get("provedor") or "")


def _baixar(dados, nome, tipo):
    """Resposta para baixar um arquivo montado na hora. O nome pode ter qualquer letra (acento, japonês)."""
    return Response(dados, media_type=tipo, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(nome)}"})


@app.get("/api/obras/{obra}/glossario.csv")
def baixar_glossario(obra: str):
    bib = _json(pasta_obra(obra) / "biblia.json", {})
    return _baixar(roteiro.glossario_csv(bib.get("glossary", [])), f"{safe(bib.get('series', obra))} - Glossário.csv", "text/csv; charset=utf-8")


@app.post("/api/obras/{obra}/glossario/ler")
async def ler_glossario(obra: str, arquivo: UploadFile = File(...)):
    """Só lê o arquivo: a pessoa confere na tela e salva."""
    pasta_obra(obra)
    return {"termos": _tentar(roteiro.ler_glossario, arquivo.filename, await arquivo.read())}


async def _recebidas(arquivos):
    """Arquivos enviados (imagens, .cbz ou .zip) -> [(nome, bytes)] só de imagens, em ordem natural do nome."""
    lista = []
    for f in arquivos:
        b = await f.read()
        if f.filename.lower().endswith((".cbz", ".zip")):
            try:
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    lista += [(n, z.read(n)) for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n and Path(n).suffix.lower() in IMG_EXT]
            except Exception:
                raise HTTPException(400, f"não consegui abrir {f.filename}: arquivo corrompido ou com senha")
        else:
            lista.append((f.filename, b))
    lista = sorted(((n, b) for n, b in lista if Path(n).suffix.lower() in IMG_EXT), key=lambda x: importar.natural(x[0]))
    if not lista:
        raise HTTPException(400, "nenhuma imagem (png, jpg, webp) encontrada")
    return lista


def _imagem(nome, b):
    try:
        return abrir_rgb(io.BytesIO(b))
    except Exception:
        raise HTTPException(400, f"não consegui abrir a imagem {nome}: arquivo corrompido?")


def _salvar_imagens(dest: Path, arquivos):
    """[(nome, bytes)] -> dest/001.png, 002.png..."""
    dest.mkdir(parents=True, exist_ok=True)
    def uma(k):
        guardar_png(_imagem(*arquivos[k]), dest / f"{k + 1:03d}.png", 1)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(uma, range(len(arquivos))))
    return len(arquivos)


@app.post("/api/obras/{obra}/capitulos")
async def novo_capitulo(obra: str, numero: str = Form(...), arquivos: list[UploadFile] = File(...)):
    root = pasta_obra(obra)
    if not re.fullmatch(r"\d+(\.\d+)?", numero.strip()):
        raise HTTPException(400, "número do capítulo inválido (ex.: 12 ou 12.5)")
    cdir = root / "capitulos" / f"cap{chap_label(numero.strip())}"
    if (cdir / "input").exists():
        raise HTTPException(409, "esse capítulo já existe")
    ja_existia = cdir.exists(); lista = await _recebidas(arquivos)
    try:
        n = await run_in_threadpool(_salvar_imagens, cdir / "input", lista)      # fora do laço: a tela segue respondendo
    except Exception:            # nada pela metade: senão a nova tentativa diria "já existe"
        shutil.rmtree(cdir / "input" if ja_existia else cdir, ignore_errors=True); raise
    bp = root / "biblia.json"; bib = _json(bp, {}); adivinhou = tira.definir(bib, cdir)
    if adivinhou:
        gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1))
    return {"id": cdir.name, "paginas": n, "formato": bib.get("formato", PAGINA), "adivinhou": adivinhou}


@app.delete("/api/obras/{obra}/capitulos/{cap}")
def apagar_capitulo(obra: str, cap: str):
    p = pasta_cap(obra, cap); _livre(obra, cap)
    link.encerrar(pasta_obra(obra).name, cap)
    with ESTUDIO.vez:
        shutil.rmtree(p)
    return {"ok": True}


# ------------------------------------------------------------------ fila de tarefas (fila.py)
@app.post("/api/obras/{obra}/traduzir")
async def traduzir(obra: str, req: Request):
    root = pasta_obra(obra); d = await req.json()
    caps = [c for c in d.get("capitulos", []) if re.fullmatch(r"cap\d+(\.\d+)?", c) and (root / "capitulos" / c).exists()]
    if not caps:
        raise HTTPException(400, "escolha ao menos um capítulo")
    prov = d.get("provedor") or sistema()["provedor_padrao"]
    if prov not in PROVEDORES:
        raise HTTPException(400, "provedor inválido")
    config.salvar_cfg(provedor=prov)
    return fila.enfileirar(Job(root.name, _serie(root), caps, prov, not d.get("reler")))


def _serie(root):
    return _json(root / "biblia.json", {}).get("series", root.name)


def _job(jid) -> Job:
    if jid not in JOBS:
        raise HTTPException(404, "tarefa não encontrada")
    return JOBS[jid]


@app.get("/api/jobs")
def jobs(ativos: bool = False):
    """ativos: só o que está andando ou parado pelo limite, sem o registro (a barra do topo pergunta a toda hora)."""
    js = list(JOBS.values())[-30:]
    return [{k: v for k, v in j.info().items() if k != "log"} for j in js if j.estado in (*fila.ATIVOS, "pausado")] if ativos else [j.info() for j in js]


@app.get("/api/jobs/{jid}")
def job(jid: str):
    return _job(jid).info()


@app.post("/api/jobs/{jid}/cancelar")
def cancelar(jid: str):
    return fila.cancelar(_job(jid))


@app.post("/api/jobs/{jid}/limite")
def decidir_limite(jid: str, d: dict = Body(...)):
    """A cota da IA acabou no meio: {"acao": "esperar" | "trocar" | "parar", "provedor"}."""
    j = _job(jid); acao, prov = d.get("acao"), d.get("provedor")
    if acao not in ("esperar", "trocar", "parar") or (acao == "trocar" and prov not in set(PROVEDORES) - {"manual", j.provider}):
        raise HTTPException(400, "opção inválida")
    if j.estado != "pausado":
        raise HTTPException(409, "esta tarefa não está parada pelo limite")
    return fila.decidir(j, acao, prov)


@app.get("/api/auditoria")
def ver_auditoria():
    return auditoria.retrato()


@app.post("/api/registro")
def anotar_erro(d: dict = Body(...)):
    """Erro que aconteceu na tela."""
    registro.anotar("tela", str(d.get("texto") or "")[:600], str(d.get("detalhe") or "")[:4000])
    return {"ok": True}


@app.post("/api/registro/pasta")
def pasta_registro():
    return _abrir(str(registro.pasta()))


@app.post("/api/jobs/{jid}/retomar")
def retomar(jid: str):
    j = _job(jid); raiz = pasta_obra(j.obra)
    if not all((raiz / "capitulos" / c / "input").exists() for c in j.caps[0 if j.aviso else j.feitos:]):
        raise HTTPException(409, "um capítulo desta tarefa foi apagado")
    return fila.retomar(j)


# ------------------------------------------------------------------ editor
def _formato_cap(cdir, bib):
    return tira.do_capitulo(cdir / "work", bib)


def _direita(cdir, bib):
    """Leitura da direita para a esquerda? (mesma regra de batch.ambiente + lang.rtl)"""
    return bib["leitura"] == "rtl" if bib.get("leitura") else _formato_cap(cdir, bib) != TIRA and bib.get("lang", "en") in ("ja", "en")


CAMPOS_EDITOR = (*revisao.CAMPOS_TEXTO, *revisao.CAMPOS_FORMA, "ia")


def _paginas(cdir: Path, bib, so=None, lidas=False, mudar=None):
    """Páginas do capítulo como o editor mostra: o que foi lido, a resposta da IA, as edições e o último desenho."""
    from PIL import Image
    work = cdir / "work"; rel = _json(cdir / "output" / "relatorio.json", {}); rev = revisao.ler(work); direita = _direita(cdir, bib)
    trad = {(t["page"], t["id"]): t for t in _json(work / "traducao.json", [])}
    if not trad:                                    # capítulos antigos: lê o cache da IA
        for f in sorted(work.glob("llm_bloco_*.json")) + sorted(work.glob("llm_extra_*.json")):
            for t in _json(f, {}).get("items", []):
                trad[(str(t["page"]), t["id"])] = t
    rep = {(r["page"], r["id"]): r for r in rel.get("items", []) if "id" in r}; ctx = duvidas.contexto(trad, rep, rev["itens"], bib)
    qa = {}
    for r in rel.get("items", []):
        if "qa" in r:
            qa.setdefault(r["page"], []).append(r["qa"])
    out = []
    for img in sorted(p for p in (cdir / "input").glob("*") if p.suffix.lower() in IMG_EXT):
        pg = img.stem
        if so and pg != so:
            continue
        dj = edicao.pagina(work, pg, rev, direita)
        if dj.get("size"):
            W, H = dj["size"]
        elif lidas:
            continue
        else:
            with Image.open(img) as im:
                W, H = im.size
        itens = []; aceitos = rev["paginas"].get(pg, {}).get("visto", {})
        for it in dj["items"]:
            k = (pg, it["id"]); t = trad.get(k, {}); r = rep.get(k, {}); ed = rev["itens"].get(edicao.chave(*k), {})
            if mudar and it["id"] in mudar:                      # como ficaria com esta mudança
                ed = {c: v for c, v in {**ed, **mudar[it["id"]]}.items() if v is not None}
            humano = "translation" in ed
            itens.append({"id": it["id"], "rot": edicao.rotulo(it["id"]), "novo": bool(it.get("novo")), "tipo": it["kind"], "box": it["box"], "balao": it.get("bubble"),
                          "ocr": t.get("ocr_fixed") or it["ocr"], "ocr_bruto": it["ocr"],
                          "traducao": t.get("translation_ia", t.get("translation", "")) if t.get("humano") else t.get("translation", ""), "curta": t.get("short", ""),
                          "acao": t.get("action") or ("translate" if humano else "pendente"),
                          "confianca": t.get("confidence"), "nota_ia": t.get("note", ""), "sfx": bool(t.get("is_sfx")),
                          "lint": t.get("lint") or r.get("lint") or [], "coube": r.get("fit"), "revisar": bool(r.get("review")),
                          "fonte": ed.get("font") or t.get("font") or r.get("font"), "tamanho": r.get("size"), "tamanho_original": r.get("max_size"), "usado": r.get("used"),
                          "moldura": r.get("moldura") or r.get("rect"), "giro": r.get("giro") or 0, "estilo": r.get("estilo"), "cor": r.get("cor"), "cor_contorno": r.get("cor_contorno"), "contorno": r.get("contorno"),
                          "estado": ed.get("estado") or ("traduzido" if t or humano else "rascunho"), "humano": bool(t.get("humano")),
                          "editado": {c: ed[c] for c in CAMPOS_EDITOR if c in ed},
                          "nota": ed.get("nota", ""), "comentarios": ed.get("comentarios", [])}); i = itens[-1]
            i["motivos"] = duvidas.do_item(i, ctx); i["conferir"] = duvidas.na_fila(i["motivos"], i["estado"], ed.get("visto"), aceitos.get(str(it["id"])))
        saida = cdir / "output" / f"{pg}.png"; limpa = arquivo_limpo(work, pg, rev)
        out.append({"id": pg, "w": W, "h": H, "itens": itens, "qa": qa.get(pg, []), "traduzida": saida.exists(), "lida": (work / f"{pg}.json").exists(), "aprovada": revisao.aprovada(rev, pg),
                    "pincel": len(rev["pincel"].get(pg, {})), "limpa": limpa.stat().st_mtime_ns // 10**6 if limpa else 0,
                    "v": saida.stat().st_mtime_ns // 10**6 if saida.exists() else 0, "v0": img.stat().st_mtime_ns // 10**6})
    return out


def arquivo_limpo(work, pg, rev=None):
    from .limpa import arquivo
    return arquivo(work, pg, bool((rev or revisao.ler(work))["pincel"].get(pg)))


@app.get("/api/obras/{obra}/cap/{cap}")
def capitulo(obra: str, cap: str):
    cdir = pasta_cap(obra, cap); work = cdir / "work"; bib = _json(pasta_obra(obra) / "biblia.json", {}); rev = revisao.ler(work)
    return {"obra": obra, "nome": bib.get("series", obra), "cap": cap, "numero": cap[3:], "lang": bib.get("lang", "en"),
            "to": bib.get("lang_dst", "pt-br"), "glossario": bib.get("glossary", []),
            "resumo": _json(cdir / "output" / "relatorio.json", {}).get("summary", ""), "formato": _formato_cap(cdir, bib), "direita": _direita(cdir, bib),
            "paginas": _paginas(cdir, bib), "qc": rev["qc"], "historico": rev["historico"][-50:], "desfazer": revisao.pode(work),
            "link": bool(link.estado(pasta_obra(obra).name, cap)), "pendentes": [p.name for p in work.glob("pendente_*.json")]}


@lru_cache(600)
def _miniatura(arq, _quando, lado=(112, 168)):
    """Começo da página em tamanho de selo (a tira inteira viraria um risco)."""
    im = abrir_rgb(arq); w, h = im.size; im = im.crop((0, 0, w, min(h, int(w * 1.5)))); im.thumbnail(lado); b = io.BytesIO(); im.save(b, "JPEG", quality=80)
    return b.getvalue()


@app.get("/api/obras/{obra}/cap/{cap}/img/{tipo}/{pg}.png")
def imagem(obra: str, cap: str, tipo: str, pg: str):
    if tipo not in ("input", "output", "limpa", "mini", "capa") or not re.fullmatch(r"\d{3}", pg):
        raise HTTPException(400, "inválido")
    cdir = pasta_cap(obra, cap)
    if tipo == "capa":
        tipo, lado = "mini", (400, 600); f = cdir / "output" / f"{pg}.png"; f = f if f.exists() else next((cdir / "input").glob(f"{pg}.*"), None)
    else:
        lado = (112, 168); f = arquivo_limpo(cdir / "work", pg) if tipo == "limpa" else cdir / "output" / f"{pg}.png" if tipo == "output" else next((cdir / "input").glob(f"{pg}.*"), None)
    if not f or not f.exists():
        raise HTTPException(404, "página ainda não traduzida")
    if tipo == "mini":
        return Response(_miniatura(f, f.stat().st_mtime_ns, lado), media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


def _pagina(obra, cap, pg):
    """(pasta do capítulo, bíblia, tamanho da página); 404 se ela não existe."""
    cdir = pasta_cap(obra, cap)
    if not re.fullmatch(r"\d{3}", pg) or not (img := next((cdir / "input").glob(f"{pg}.*"), None)):
        raise HTTPException(404, "página não encontrada")
    from PIL import Image
    with Image.open(img) as im:
        return cdir, _json(pasta_obra(obra) / "biblia.json", {}), im.size


def _depois(cdir, bib, pg, **mais):
    """O que a tela precisa para se atualizar depois de uma edição."""
    return {"pagina": next(iter(_paginas(cdir, bib, pg)), None), "desfazer": revisao.pode(cdir / "work"), **mais}


def _autor():
    return config.ler_cfg().get("papel", "você")


def _tentar(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except (ValueError, TypeError, KeyError, IndexError) as e:
        raise HTTPException(400, str(e) if type(e) is ValueError else "pedido inválido")


def _conferir(campo, v, tamanho):
    """Valor de um campo do item, já no formato gravado. None = volta ao automático."""
    def exigir(ok):
        if not ok:
            raise ValueError(f"valor inválido em {revisao.ROTULOS.get(campo, campo)}")
        return v
    if v is None:
        return None
    if campo in ("translation", "short", "ocr_fixed", "nota", "comentario"):
        return exigir(isinstance(v, str))
    if campo == "quadro":
        x0, y0, x1, y1 = (int(round(float(n))) for n in v); W, H = tamanho
        exigir(x1 - x0 >= edicao.MIN_LADO and y1 - y0 >= edicao.MIN_LADO and x0 < W and y0 < H and x1 > 0 and y1 > 0 and x1 - x0 <= 2 * W and y1 - y0 <= 2 * H)
        return [x0, y0, x1, y1]
    if campo == "desl":
        dx, dy = (int(round(float(n))) for n in v); exigir(abs(dx) <= tamanho[0] and abs(dy) <= tamanho[1])
        return [dx, dy] if dx or dy else None
    if campo == "giro":
        g = round(float(v), 1); exigir(-360 <= g <= 360); g = (g + 180) % 360 - 180
        return round(g, 1) or None
    if campo == "tamanho":
        exigir(4 <= int(v) <= 400); return int(v)
    if campo == "font":
        return exigir(v in {f.name for f in FONTS.glob("*.ttf")})
    if campo in ("cor", "borda"):
        exigir(isinstance(v, str) and (re.fullmatch(r"#[0-9a-fA-F]{6}", v) or campo == "borda" and v == "sem")); return v.lower()
    return exigir(v in {"action": ("translate", "keep", "limpar"), "estado": ("rascunho", "traduzido", "revisado", "aprovado"),
                        "modo": ("texto", "legenda"), "caixa": ("alta", "normal")}[campo])


def _visto(cdir, bib, pg, iid, mud):
    """Os motivos que a pessoa aceita ao marcar o texto como conferido, já com a mudança que vai junto. O encaixe de um texto
    que acabou de mudar ainda não foi visto por ninguém: se não couber, o texto volta para a fila."""
    novo = {c: v for c, v in mud.items() if c in CAMPOS_EDITOR}
    it = next(i for p in _paginas(cdir, bib, pg, mudar={iid: novo}) for i in p["itens"] if i["id"] == iid)
    fora = duvidas.DO_DESENHO if set(novo) - {"ocr_fixed"} else set()
    return [m["cod"] for m in it["motivos"] if m["cod"] not in fora | {"sem_traducao"}]      # sem texto não há o que aprovar


@app.put("/api/obras/{obra}/cap/{cap}/itens/{pg}/{iid}")
async def editar_item(obra: str, cap: str, pg: str, iid: int, req: Request):
    d = await req.json(); cdir, bib, tam = _pagina(obra, cap, pg); work = cdir / "work"
    campos = (*revisao.CAMPOS_TEXTO, *revisao.CAMPOS_FORMA, "estado", "nota", "comentario")
    ok = {k: _tentar(_conferir, k, v, tam) for k, v in d.items() if k in campos}
    if not any(it["id"] == iid for it in edicao.pagina(work, pg)["items"]):
        raise HTTPException(404, "caixa não encontrada")
    if "estado" in ok:
        ok["visto"] = _visto(cdir, bib, pg, iid, ok) if ok["estado"] in duvidas.PRONTOS else None
    it = revisao.editar(work, pg, iid, ok, autor=_autor()); r = _depois(cdir, bib, pg)
    return {**it, "pagina_aprovada": r["pagina"]["aprovada"], **r}


@app.get("/api/obras/{obra}/cap/{cap}/itens/{pg}/{iid}/termo")
def termo_mudado(obra: str, cap: str, pg: str, iid: int):
    """Depois de uma edição: a pessoa trocou a tradução de um termo do glossário?"""
    cdir, bib, _ = _pagina(obra, cap, pg); it = next((i for p in _paginas(cdir, bib, pg) for i in p["itens"] if i["id"] == iid), None)
    if not it or "translation" not in it["editado"]:
        return None
    return memoria.sugerir(it["traducao"], it["editado"]["translation"], roteiro.original(it), bib.get("glossary", []))


def _ids(d):
    return [int(i) for i in d["ids"]]


def _trad(work, pg):
    return {t["id"]: t for t in _json(work / "traducao.json", []) if t["page"] == pg}


@app.post("/api/obras/{obra}/cap/{cap}/caixas/{pg}")
async def nova_caixa(obra: str, cap: str, pg: str, req: Request):
    d = await req.json(); cdir, bib, tam = _pagina(obra, cap, pg)
    return _depois(cdir, bib, pg, id=_tentar(lambda: edicao.criar(cdir / "work", pg, d["box"], tam, _autor())))


@app.post("/api/obras/{obra}/cap/{cap}/caixas/{pg}/{iid}/ler")
def ler_caixa(obra: str, cap: str, pg: str, iid: int):
    """Lê o texto original de uma caixa criada à mão (OCR local)."""
    cdir, bib, _ = _pagina(obra, cap, pg)
    return _depois(cdir, bib, pg, lido=_estudio("ler_caixa", cap=str(cdir), pg=pg, id_=iid))


@app.post("/api/obras/{obra}/cap/{cap}/caixas/{pg}/{acao}")
async def mudar_caixas(obra: str, cap: str, pg: str, acao: str, req: Request):
    d = await req.json(); cdir, bib, _ = _pagina(obra, cap, pg); work = cdir / "work"; dir_ = _direita(cdir, bib); ids = _tentar(_ids, d)
    if acao == "juntar":
        return _depois(cdir, bib, pg, id=_tentar(edicao.juntar, work, pg, ids, _trad(work, pg), dir_, _autor()))
    if acao == "dividir":
        return _depois(cdir, bib, pg, id=_tentar(lambda: edicao.dividir(work, pg, ids[0], _trad(work, pg), dir_, _autor()))[0])
    if acao == "apagar":
        _tentar(edicao.apagar, work, pg, ids, _autor()); return _depois(cdir, bib, pg)
    if acao == "traduzir":
        its = {i["id"]: i for i in _paginas(cdir, bib, pg)[0]["itens"]}
        textos = {i: (its[i]["editado"].get("ocr_fixed") or its[i]["ocr"]).strip() for i in ids if i in its}
        if not textos or not all(textos.values()):
            raise HTTPException(400, "escreva o texto original antes de pedir a tradução")
        prov = sistema()["provedor_padrao"]
        if prov == "manual":
            raise HTTPException(400, "escolha nos Ajustes uma IA que responda direto; pelo MCP não dá para traduzir uma caixa só")
        for i, t in textos.items():
            revisao.editar(work, pg, i, {"ia": t, "translation": None, "short": None, "action": None}, autor=_autor())
        root = pasta_obra(obra); job = fila.enfileirar(Job(root.name, _serie(root), [cap], prov, True, [pg], tipo="caixas"))
        return _depois(cdir, bib, pg, job=job)
    raise HTTPException(404, "ação desconhecida")


@app.post("/api/obras/{obra}/cap/{cap}/pincel/{pg}")
async def pincel(obra: str, cap: str, pg: str, req: Request):
    d = await req.json(); cdir, bib, tam = _pagina(obra, cap, pg); _tentar(edicao.pincelar, cdir / "work", pg, d, tam, _autor())
    return _depois(cdir, bib, pg)


@app.delete("/api/obras/{obra}/cap/{cap}/pincel/{pg}")
def limpar_pincel(obra: str, cap: str, pg: str):
    cdir, bib, _ = _pagina(obra, cap, pg); edicao.limpar_pincel(cdir / "work", pg, _autor())
    return _depois(cdir, bib, pg)


@app.post("/api/obras/{obra}/cap/{cap}/historico/{acao}")
def desfazer(obra: str, cap: str, acao: str):
    if acao not in ("desfazer", "refazer"):
        raise HTTPException(404, "ação desconhecida")
    cdir = pasta_cap(obra, cap); r = getattr(revisao, acao)(cdir / "work")
    if not r:
        return {"rotulo": None, "pagina": None, "desfazer": revisao.pode(cdir / "work")}
    return _depois(cdir, _json(pasta_obra(obra) / "biblia.json", {}), r["pagina"], rotulo=r["rotulo"], desenho=r["desenho"])


def _estudio(fn, **kw):
    try:
        return ESTUDIO.pedir(fn, **kw)
    except RuntimeError as e:
        raise HTTPException(500, str(e))


@app.post("/api/obras/{obra}/cap/{cap}/paginas/{pg}/desenhar")
def desenhar_pagina(obra: str, cap: str, pg: str):
    """Redesenha a página com as edições gravadas (menos de um segundo, sem IA)."""
    cdir, bib, _ = _pagina(obra, cap, pg); root = pasta_obra(obra)
    if fila.ocupado(root.name, cap):
        return {"ocupado": True}
    if _estudio("desenhar", cap=str(cdir), pg=pg):
        return _depois(cdir, bib, pg)
    return {"job": fila.enfileirar(Job(root.name, _serie(root), [cap], sistema()["provedor_padrao"], True, None, tipo="redesenhar"))}


# ------------------------------------------------------------------ páginas do capítulo
def _arranjar(fn, obra, cap, *a, **kw):
    cdir = pasta_cap(obra, cap); _livre(obra, cap)
    with ESTUDIO.vez, revisao.TRAVA:
        return _tentar(fn, cdir, *a, **kw)


@app.put("/api/obras/{obra}/cap/{cap}/paginas")
def ordenar_paginas(obra: str, cap: str, d: dict = Body(...)):
    ordem = [str(p) for p in d.get("ordem", [])]
    if sorted(ordem) != paginas.nomes(pasta_cap(obra, cap)):
        raise HTTPException(400, "a ordem precisa ter todas as páginas, uma vez cada")
    return {"mapa": _arranjar(paginas.arranjar, obra, cap, ordem)}


@app.post("/api/obras/{obra}/cap/{cap}/paginas")
async def acrescentar_paginas(obra: str, cap: str, posicao: int = Form(...), arquivos: list[UploadFile] = File(...)):
    """Coloca as imagens antes da página de índice `posicao` (0 = no começo)."""
    imgs = [_imagem(n, b) for n, b in await _recebidas(arquivos)]; ordem = paginas.nomes(pasta_cap(obra, cap))
    k = min(max(posicao, 0), len(ordem)); mapa = await run_in_threadpool(_arranjar, paginas.arranjar, obra, cap, ordem[:k] + [None] * len(imgs) + ordem[k:], imgs)
    return {"mapa": mapa, "novas": [f"{k + i + 1:03d}" for i in range(len(imgs))]}


@app.post("/api/obras/{obra}/cap/{cap}/paginas/{pg}/trocar")
async def trocar_pagina(obra: str, cap: str, pg: str, manter: bool = Form(False), arquivo: UploadFile = File(...)):
    _pagina(obra, cap, pg); nome, b = (await _recebidas([arquivo]))[0]
    await run_in_threadpool(_arranjar, paginas.trocar, obra, cap, pg, _imagem(nome, b), manter)
    return {"ok": True}


@app.delete("/api/obras/{obra}/cap/{cap}/paginas/{pg}")
def apagar_pagina(obra: str, cap: str, pg: str):
    _pagina(obra, cap, pg); ordem = [p for p in paginas.nomes(pasta_cap(obra, cap)) if p != pg]
    if not ordem:
        raise HTTPException(400, "é a única página: apague o capítulo na tela da obra")
    return {"mapa": _arranjar(paginas.arranjar, obra, cap, ordem)}


@app.post("/api/obras/{obra}/cap/{cap}/qc")
async def novo_qc(obra: str, cap: str, req: Request):
    d = await req.json()

    def fn(rv):
        q = {"id": max([x["id"] for x in rv["qc"]] + [0]) + 1, "page": str(d.get("page")), "x": float(d.get("x", 50)), "y": float(d.get("y", 50)),
             "categoria": d.get("categoria", "texto"), "gravidade": d.get("gravidade", "media"), "texto": d.get("texto", ""),
             "estado": "aberto", "quando": time.strftime("%Y-%m-%d %H:%M")}
        rv["qc"].append(q); return q
    return revisao.alterar(pasta_cap(obra, cap) / "work", fn)


@app.put("/api/obras/{obra}/cap/{cap}/qc/{qid}")
async def editar_qc(obra: str, cap: str, qid: int, req: Request):
    d = await req.json()

    def fn(rv):
        q = next((q for q in rv["qc"] if q["id"] == qid), None)
        if q:
            q.update({k: v for k, v in d.items() if k in ("estado", "texto", "categoria", "gravidade")})
        return q
    q = revisao.alterar(pasta_cap(obra, cap) / "work", fn)
    if not q:
        raise HTTPException(404, "apontamento não encontrado")
    return q


@app.delete("/api/obras/{obra}/cap/{cap}/qc/{qid}")
def apagar_qc(obra: str, cap: str, qid: int):
    revisao.alterar(pasta_cap(obra, cap) / "work", lambda rv: rv.update(qc=[q for q in rv["qc"] if q["id"] != qid]))
    return {"ok": True}


def _aprovar(cdir, ok, pg=None):
    """Uma página ou todas as traduzidas. Aprovar é a palavra final da pessoa: o que estava na fila por dúvida sai dela
    (menos balão sem tradução). Devolve as páginas mudadas."""
    pags = {p["id"]: {str(i["id"]): [m["cod"] for m in i["motivos"]] for i in p["itens"] if i["motivos"]}
            for p in _paginas(cdir, _json(cdir.parents[1] / "biblia.json", {}), pg) if pg or p["traduzida"] or not ok}
    if ok:                                      # a pessoa apagou a tradução e aprovou: o balão fica sem texto
        for k, e in revisao.ler(cdir / "work")["itens"].items():
            p, _, i = k.partition("#")
            if p in pags and e.get("translation") == "" and e.get("action", "translate") == "translate" and not e.get("apagada"):
                revisao.editar(cdir / "work", p, int(i), {"action": "limpar"}, _autor())
    revisao.aprovar(cdir / "work", pags, ok)
    return list(pags)


@app.post("/api/obras/{obra}/cap/{cap}/paginas/{pg}/aprovar")
def aprovar(obra: str, cap: str, pg: str, d: dict = Body({})):
    cdir, *_ = _pagina(obra, cap, pg); ok = bool(d.get("aprovada", True)); _aprovar(cdir, ok, pg)
    return {"aprovada": ok}


@app.post("/api/obras/{obra}/cap/{cap}/aprovar")
def aprovar_tudo(obra: str, cap: str, d: dict = Body({})):
    """O capítulo inteiro de uma vez."""
    cdir = pasta_cap(obra, cap); ok = bool(d.get("aprovada", True)); pags = _aprovar(cdir, ok)
    if not pags:
        raise HTTPException(409, "traduza o capítulo antes de aprovar")
    return {"aprovada": ok, "paginas": len(pags), **{k: v for k, v in _resumo_cap(cdir).items() if k in ("revisar", "etapa")}}


@app.post("/api/obras/{obra}/cap/{cap}/renderizar")
async def renderizar(obra: str, cap: str, req: Request):
    pasta_cap(obra, cap); root = pasta_obra(obra); d = await req.json()
    pags = [p for p in d.get("paginas", []) if re.fullmatch(r"\d{3}", p)]
    prov = sistema()["provedor_padrao"]
    return fila.enfileirar(Job(root.name, _serie(root), [cap], prov, True, pags or None, tipo="traduzir" if pags else "redesenhar"))


# ------------------------------------------------------------------ exportar
@app.post("/api/obras/{obra}/cap/{cap}/arquivos")
def em_dia(obra: str, cap: str):
    """CBZ e PDF iguais ao que está no editor. Sem IA e fora da fila: não espera a tradução dos outros capítulos.
    "ocupado": há uma tarefa com este capítulo, e ela mesma gera os arquivos no fim."""
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap)
    if fila.ocupado(root.name, cap):
        return {"ocupado": True}
    if not any((cdir / "output").glob("*.png")):
        raise HTTPException(409, "traduza o capítulo antes de exportar")
    r = _estudio("arquivos", cap=str(cdir))
    if r is None:                               # feito numa versão antiga: passa uma vez pelo redesenho completo
        return {"job": fila.enfileirar(Job(root.name, _serie(root), [cap], sistema()["provedor_padrao"], True, None, tipo="redesenhar"))}
    return {"refeito": r}


@app.get("/api/obras/{obra}/cap/{cap}/exportar")
def exportar(obra: str, cap: str):
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); tag = f"Cap. {chap_label(cap[3:])} "
    novo = max((p.stat().st_mtime for p in [*(cdir / "output").glob("*.png"), *(cdir / "work").glob("paginas.mudou")]), default=0)
    tipos = {".cbz": "CBZ", ".pdf": "PDF de prova", ".zip": "Fatias em JPG", ".html": "Prova do cliente"}
    arquivos = [{"nome": f.name, "tipo": "PSD em camadas" if f.name.endswith(FIM_PSD) else tipos[f.suffix], "tamanho": f.stat().st_size,
                 "quando": f.stat().st_mtime, "desatualizado": f.stat().st_mtime < novo} for f in sorted(root.iterdir()) if f.suffix in tipos and tag in f.name]
    r = _resumo_cap(cdir); cap_d = capitulo(obra, cap)
    nao_coube = sum(1 for p in cap_d["paginas"] for i in p["itens"] if i["coube"] is False)
    sem = sum(not p["traduzida"] for p in cap_d["paginas"])
    checks = [
        {"ok": sem == 0, "texto": "Todas as páginas traduzidas", "detalhe": f"{sem} sem tradução, fora dos arquivos" if sem else ""},
        {"ok": r["pendentes"] == 0, "texto": "Todos os blocos traduzidos", "detalhe": f'{r["pendentes"]} bloco(s) pendente(s)' if r["pendentes"] else ""},
        {"ok": r["revisar"] == 0, "texto": "Fila de revisão vazia", "detalhe": f'{r["revisar"]} para conferir' if r["revisar"] else "", "modo": "rev"},
        {"ok": nao_coube == 0, "texto": "Todo texto cabe no balão", "detalhe": f"{nao_coube} não coube" if nao_coube else ""},
        {"ok": r["qc_abertos"] == 0, "texto": "Apontamentos de QC fechados", "detalhe": f'{r["qc_abertos"]} aberto(s)' if r["qc_abertos"] else ""},
    ]
    if 0 < r["aprovadas"] < r["paginas"]:       # aprovar é opcional: só aparece para quem começou a aprovar
        checks.append({"ok": False, "texto": "Páginas aprovadas", "detalhe": f'{r["aprovadas"]} de {r["paginas"]}', "acao": "aprovar"})
    cli = prova.situacao(cdir)
    if cli:
        falta = {"esperando": "esperando a resposta", "ajustes": "pediu ajustes"}.get(cli["estado"]) or (f'{len(cli["mudou"])} página(s) mudaram depois' if cli["mudou"] else "")
        checks.append({"ok": not falta, "texto": "Cliente aprovou", "detalhe": falta})
    dest = entrega.destino(root, _json(root / "biblia.json", {}))
    return {"destino": str(dest or ""), "arquivos": arquivos, "checks": checks, "pasta": str(root), "paginas": r["paginas"], "aprovadas": r["aprovadas"], "traduzido": any(p["traduzida"] for p in cap_d["paginas"]),
            "fatias": [{"id": k, "nome": v["nome"], "texto": v["texto"]} for k, v in tira.SAIDAS.items()] if cap_d["formato"] == TIRA else [],
            "credito": _json(root / "biblia.json", {}).get("credito", "")}


@app.post("/api/obras/{obra}/cap/{cap}/entregar")
def entregar(obra: str, cap: str, d: dict = Body({})):
    """Copia os arquivos prontos para a pasta de exportação. pasta: só desta vez; sem ela, a da obra ou a geral."""
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); _livre(obra, cap); _tudo_traduzido(cdir, "para a pasta")
    tipos = [t for t in entrega.TIPOS if t in (d.get("tipos") or ["cbz"])]
    dest = _pasta(d["pasta"]) / root.name if d.get("pasta") else entrega.destino(root, _json(root / "biblia.json", {}))
    if not dest or not tipos:
        raise HTTPException(400, "escolha a pasta e pelo menos um tipo de arquivo")
    try:
        return {"pasta": str(dest), "arquivos": entrega.entregar(root, cdir, _titulo_cap(root, cap), tipos, dest)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.put("/api/obras/{obra}/pasta-exportar")
def pasta_da_obra(obra: str, d: dict = Body({})):
    """Pasta só desta obra; vazio volta a usar a geral."""
    bp = pasta_obra(obra) / "biblia.json"; p = str(_pasta(d["pasta"])) if d.get("pasta") else ""; bib = _json(bp, {})
    bib.pop("pasta_exportar", None)
    if p:
        bib["pasta_exportar"] = p
    gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1))
    return {"pasta": p, "destino": str(entrega.destino(bp.parent, bib) or "")}


FIM_PSD = " - PSD.zip"


def _titulo_cap(root, cap):
    """"Obra - Cap. 001 [PT-BR]", o começo do nome dos arquivos exportados."""
    bib = _json(root / "biblia.json", {})
    return f"{safe(bib.get('series', root.name))} - Cap. {chap_label(cap[3:])} [{ROTULO.get(bib.get('lang_dst', 'pt-br'), '?')}]"


def _tudo_traduzido(cdir, para):
    if any(not (cdir / "output" / f"{p}.png").exists() for p in paginas.nomes(cdir)):
        raise HTTPException(409, f"traduza o capítulo inteiro antes de exportar {para}")


@app.post("/api/obras/{obra}/cap/{cap}/psd")
def gerar_psd(obra: str, cap: str):
    """Páginas em camadas com texto editável, num .zip com as fontes. Uma página por pedido ao processo do editor:
    entre elas, quem está editando outro capítulo é atendido."""
    _pro("psd")
    from . import psd
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); _livre(obra, cap); _tudo_traduzido(cdir, "em PSD"); fontes = set()
    doc = Documento.montar(cdir / "input", _formato_cap(cdir, _json(root / "biblia.json", {}))); dest = root / (_titulo_cap(root, cap) + FIM_PSD)
    with tempfile.TemporaryDirectory(prefix="kuroko-psd-", dir=root) as tmp:
        for g in psd.grupos(doc):
            nome = g[0] if len(g) == 1 else f"{g[0]}-{g[-1]}"
            fontes |= set(_estudio("psd", cap=str(cdir), pags=g, destino=str(Path(tmp) / f"{nome}.psd")))
        psd.empacotar(Path(tmp), fontes, dest)
    return {"arquivo": dest.name, "tamanho": dest.stat().st_size}


@app.get("/api/obras/{obra}/cap/{cap}/roteiro.{ext}")
def baixar_roteiro(obra: str, cap: str, ext: str):
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); linhas = roteiro.linhas(_paginas(cdir, _json(root / "biblia.json", {}))); nome = _titulo_cap(root, cap)
    if ext == "csv":
        return _baixar(roteiro.csv_bytes(roteiro.COLUNAS, linhas), f"{nome} - Roteiro.csv", "text/csv; charset=utf-8")
    if ext == "docx":
        return _baixar(roteiro.docx_bytes(nome, linhas), f"{nome} - Roteiro.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    raise HTTPException(404, "formato desconhecido")


@app.post("/api/obras/{obra}/cap/{cap}/roteiro")
async def trazer_roteiro(obra: str, cap: str, arquivo: UploadFile = File(...), aplicar: bool = Form(False)):
    """Mostra o que o roteiro editado muda; com aplicar, grava as traduções e redesenha as páginas mudadas."""
    _pro("roteiro")
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); b = await arquivo.read()

    def fazer():
        r = roteiro.comparar(_paginas(cdir, _json(root / "biblia.json", {})), _tentar(roteiro.ler_roteiro, arquivo.filename, b))
        if aplicar and r["mudam"]:
            pags = roteiro.aplicar(cdir / "work", r["mudam"], _autor())
            r["job"] = fila.enfileirar(Job(root.name, _serie(root), [cap], sistema()["provedor_padrao"], True, pags, tipo="redesenhar"))
        return r
    return await run_in_threadpool(fazer)


@app.post("/api/obras/{obra}/cap/{cap}/fatias/{saida}")
def gerar_fatias(obra: str, cap: str, saida: str):
    """Corta o capítulo traduzido no tamanho da plataforma, sem partir balão, e guarda o .zip na pasta da obra."""
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap)
    if saida not in tira.SAIDAS:
        raise HTTPException(400, "formato de saída desconhecido")
    _livre(obra, cap); _tudo_traduzido(cdir, "as fatias"); dest = root / f"{_titulo_cap(root, cap)} - {tira.SAIDAS[saida]['nome']}.zip"
    return {"arquivo": dest.name, **tira.fatiar(cdir, saida, dest)}


# ------------------------------------------------------------------ prova para o cliente (prova.py, link.py)
def _pacote(obra, cap):
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); _livre(obra, cap); _tudo_traduzido(cdir, "a prova"); bib = _json(root / "biblia.json", {})
    return root, cdir, prova.montar(cdir, f"{bib.get('series', root.name)} · Capítulo {cap[3:].lstrip('0') or '0'}", _formato_cap(cdir, bib) == TIRA)


@app.get("/api/obras/{obra}/cap/{cap}/prova")
def ver_prova(obra: str, cap: str):
    cdir = pasta_cap(obra, cap)
    return {"link": link.estado(pasta_obra(obra).name, cap), "cliente": prova.situacao(cdir), "disponivel": link.disponivel(), "instalado": link.instalado(), "mb": link.MB}


@app.post("/api/obras/{obra}/cap/{cap}/prova/arquivo")
def prova_arquivo(obra: str, cap: str):
    root, _, pac = _pacote(obra, cap); dest = root / f"{_titulo_cap(root, cap)} - Prova do cliente.html"
    gravar(dest, prova.arquivo(pac)); return {"arquivo": dest.name, "tamanho": dest.stat().st_size}


@app.post("/api/obras/{obra}/cap/{cap}/prova/link")
def prova_link(obra: str, cap: str):
    _pro("link")
    if not link.disponivel():
        raise HTTPException(409, "o link ainda não funciona neste sistema: mande o arquivo")
    root, cdir, pac = _pacote(obra, cap)
    return link.criar(root.name, cap, cdir, pac)


@app.delete("/api/obras/{obra}/cap/{cap}/prova/link")
def encerrar_link(obra: str, cap: str):
    link.encerrar(pasta_obra(obra).name, cap); return {"ok": True}


@app.post("/api/obras/{obra}/cap/{cap}/prova/resposta")
def prova_resposta(obra: str, cap: str, d: dict = Body(...)):
    try:
        return prova.receber(pasta_cap(obra, cap), prova.ler_texto(str(d.get("texto") or "")))
    except prova.Invalida as e:
        raise HTTPException(400, str(e))


@app.get("/api/obras/{obra}/arquivo/{nome}")
def baixar(obra: str, nome: str):
    f = _dentro(pasta_obra(obra) / nome, lib())
    if not f.is_file():
        raise HTTPException(404, "arquivo não encontrado")
    return FileResponse(f, filename=f.name)


@app.get("/api/obras/{obra}/cap/{cap}/png.zip")
def zip_png(obra: str, cap: str):
    cdir = pasta_cap(obra, cap); _livre(obra, cap); buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in sorted((cdir / "output").glob("*.png")):
            z.write(f, f.name)
    return _baixar(buf.getvalue(), f"{_titulo_cap(pasta_obra(obra), cap)} - PNG.zip", "application/zip")


@app.post("/api/obras/{obra}/abrir-pasta")
def abrir_pasta(obra: str, entregues: bool = False):
    root = pasta_obra(obra); dest = entrega.destino(root, _json(root / "biblia.json", {})) if entregues else None
    return _abrir(str(dest if dest and dest.is_dir() else root))


def _abrir(p):
    try:
        if os.name == "nt":
            os.startfile(p)          # noqa
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", p])
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "pasta": p, "erro": str(e)}


@app.get("/")
def index():
    h = (WEB / "index.html").read_text(encoding="utf-8").replace("/static/", f"/static/{config.versao()}/")
    return HTMLResponse(h, headers={"Cache-Control": "no-cache"})


def main(argv=None):
    import argparse, uvicorn, webbrowser
    ap = argparse.ArgumentParser(prog="kuroko serve")
    ap.add_argument("--porta", type=int, default=8765); ap.add_argument("--sem-navegador", action="store_true")
    ap.add_argument("--biblioteca", default=None, help="pasta das obras (padrão: ~/Kuroko)")
    a = ap.parse_args(argv)
    if a.biblioteca:
        config.salvar_cfg(biblioteca=str(Path(a.biblioteca).resolve()))
    PORTA["n"] = a.porta
    fila.restaurar()
    url = f"http://127.0.0.1:{a.porta}/"          # com localhost, o Windows tenta IPv6 antes e perde tempo
    print(f"Kuroko rodando em {url}  (biblioteca: {lib()})  Ctrl+C para sair")
    if not a.sem_navegador:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    threading.Thread(target=sistema, args=(True,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=a.porta, log_level="warning", timeout_keep_alive=75)


if __name__ == "__main__":
    main()
