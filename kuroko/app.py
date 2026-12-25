"""Interface do Kuroko: servidor local + editor no navegador.

    python -m kuroko serve            # abre http://127.0.0.1:8765

Só escuta em 127.0.0.1 (nada fica exposto na rede). A biblioteca é a mesma do kuroko.batch:
<biblioteca>/<Obra>/{biblia.json, capitulos/capNNN/{input,work,output}, *.cbz, *prova.pdf}
"""
import io, json, os, re, secrets, shutil, subprocess, sys, threading, time, zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config, fila, revisao, tira
from .documento import PAGINA, TIRA, abrir_rgb, gravar
from .lang import ROTULO
from .fila import JOBS, Job
from .batch import safe, chap_label

WEB = Path(__file__).resolve().parent / "web"
FONTS = Path(__file__).resolve().parent / "fonts"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
PROVEDORES = ["anthropic", "claude-code", "codex", "gemini", "openrouter", "local", "manual", "antigravity"]

app = FastAPI(title="Kuroko", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=WEB), name="static")
PORTA = {"n": 8765}


@app.middleware("http")
async def so_local(request: Request, call_next):
    """Bloqueia DNS rebinding e pedidos de outros sites: só aceita host local."""
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"erro": "acesso só pela própria máquina"}, status_code=403)
    origem = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origem and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origem):
        return JSONResponse({"erro": "origem não permitida"}, status_code=403)
    return await call_next(request)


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
def _ping_local():
    import httpx
    url = os.environ.get("MANGA_LOCAL_URL", "http://localhost:11434/v1").rstrip("/") + "/models"
    try:
        r = httpx.get(url, timeout=1.5)
        return [m.get("id") for m in r.json().get("data", [])][:12]
    except Exception:
        return None


def estado_provedores():
    from . import provedores as pv
    config.aplicar_env()
    cc, cx, ag = pv.versao("claude"), pv.versao("codex"), pv.versao("agy")
    loc = _ping_local()
    tem = lambda var: bool(os.environ.get(var)) and not os.environ[var].startswith("dummy")
    return [
        {"id": "codex", "nome": "ChatGPT (Codex CLI)", "tipo": "login", "pronto": bool(cx), "detalhe": cx or "instale o Codex e rode `codex login`",
         "nota": "Usa o plano do ChatGPT pelo programa oficial da OpenAI."},
        {"id": "claude-code", "nome": "Claude (Claude Code)", "tipo": "login", "pronto": bool(cc), "experimental": True,
         "detalhe": cc or "instale o Claude Code e rode `claude` para entrar",
         "nota": "Experimental: a Anthropic conta o uso por outros programas como uso extra do plano Pro/Max."},
        {"id": "antigravity", "nome": "Gemini (Antigravity CLI)", "tipo": "login", "pronto": bool(ag),
         "detalhe": ag or "instale o Antigravity CLI e rode `agy login`",
         "nota": "Usa a conta Google pelo programa oficial. Não envia imagens (usa a 2ª leitura do OCR)."},
        {"id": "openrouter", "nome": "OpenRouter", "tipo": "oauth", "pronto": tem("OPENROUTER_API_KEY"),
         "detalhe": "conectado" if tem("OPENROUTER_API_KEY") else "entrar pelo navegador", "nota": "Login oficial; usa os créditos da sua conta."},
        {"id": "gemini", "nome": "Gemini (AI Studio)", "tipo": "chave", "pronto": tem("GEMINI_API_KEY"),
         "detalhe": "chave guardada" if tem("GEMINI_API_KEY") else "chave grátis em aistudio.google.com/apikey"},
        {"id": "local", "nome": "LLM local (Ollama, LM Studio)", "tipo": "local", "pronto": loc is not None,
         "detalhe": ", ".join(m for m in (loc or []) if m) or ("servidor não encontrado" if loc is None else "sem modelos")},
        {"id": "manual", "nome": "Claude Code via MCP (você conduz)", "tipo": "mcp", "pronto": True,
         "detalhe": "os blocos ficam pendentes; no Claude Code peça \"traduza os pendentes do Kuroko\"",
         "nota": "Uso normal da sua assinatura Claude: é você quem roda o Claude Code."},
        {"id": "anthropic", "nome": "Claude API (chave)", "tipo": "chave", "pronto": tem("ANTHROPIC_API_KEY"),
         "detalhe": "chave guardada" if tem("ANTHROPIC_API_KEY") else "chave do Console da Anthropic"},
    ]


@app.get("/api/sistema")
def sistema():
    from . import device as dv
    cand = dv.candidatos()
    cfg = config.ler_cfg(); provs = estado_provedores()
    return {"biblioteca": str(lib()), "dispositivo": os.environ.get("MANGA_DEVICE", "auto"),
            "aceleradores": [{"id": p, "nome": dv.NOME.get(p, p)} for p in cand],
            "gpu": any(p != "CPUExecutionProvider" for p in cand),
            "provedores": provs, "provedor_padrao": cfg.get("provedor") or next((p["id"] for p in provs if p["pronto"]), "codex"),
            "python": sys.version.split()[0]}


@app.post("/api/config")
async def salvar_config(req: Request):
    d = await req.json()
    ok = {k: d[k] for k in ("provedor", "biblioteca", "tema", "papel") if k in d}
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
    return RedirectResponse("/#/?conectado=openrouter")


@app.get("/api/fontes")
def fontes():
    return sorted(f.name for f in FONTS.glob("*.ttf"))


# ------------------------------------------------------------------ obras e capítulos
def _resumo_cap(cdir: Path):
    pags = sorted(p for p in (cdir / "input").glob("*") if p.suffix.lower() in IMG_EXT)
    rel = _json(cdir / "output" / "relatorio.json", {})
    itens = [r for r in rel.get("items", []) if "id" in r]
    rev = revisao.ler(cdir / "work")
    pend = list((cdir / "work").glob("pendente_*.json"))
    abertos = sum(1 for q in rev["qc"] if q.get("estado") != "verificado")
    aprov = sum(1 for v in rev["paginas"].values() if v.get("aprovada"))
    revisar = sum(1 for r in itens if r.get("review") and not (rev["itens"].get(f'{r["page"]}#{r["id"]}', {}).get("estado") in ("revisado", "aprovado")))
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


@app.get("/api/obras")
def obras():
    out = []
    for b in sorted(lib().glob("*/biblia.json")):
        bib = _json(b, {}); caps = sorted((b.parent / "capitulos").glob("cap*"))
        out.append({"id": b.parent.name, "nome": bib.get("series", b.parent.name), "lang": bib.get("lang", "en"),
                    "to": bib.get("lang_dst", "pt-br"), "capitulos": len(caps),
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


@app.get("/api/obras/{obra}")
def obra(obra: str):
    root = pasta_obra(obra); bib = _json(root / "biblia.json", {})
    caps = sorted((root / "capitulos").glob("cap*"), key=lambda c: float(c.name[3:] or 0))
    return {"id": root.name, "nome": bib.get("series", root.name), "lang": bib.get("lang", "en"),
            "to": bib.get("lang_dst", "pt-br"), "leitura": bib.get("leitura"), "credito": bib.get("credito", ""), "formato": bib.get("formato", PAGINA),
            "glossario": bib.get("glossary", []), "capitulos": [_resumo_cap(c) for c in caps],
            "jobs": [j.info() for j in JOBS.values() if j.obra == root.name][-10:]}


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


def _salvar_imagens(dest: Path, arquivos):
    """Lista (nome, bytes) -> dest/001.png, 002.png... em ordem natural do nome."""
    nat = lambda n: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", n)]
    arquivos = sorted(((n, b) for n, b in arquivos if Path(n).suffix.lower() in IMG_EXT), key=lambda x: nat(x[0]))
    if not arquivos:
        raise HTTPException(400, "nenhuma imagem (png, jpg, webp) encontrada")
    dest.mkdir(parents=True, exist_ok=True)
    for k, (nome, b) in enumerate(arquivos, 1):
        try:
            im = abrir_rgb(io.BytesIO(b))
        except Exception:
            raise HTTPException(400, f"não consegui abrir a imagem {nome}: arquivo corrompido?")
        im.save(dest / f"{k:03d}.png")
    return len(arquivos)


@app.post("/api/obras/{obra}/capitulos")
async def novo_capitulo(obra: str, numero: str = Form(...), arquivos: list[UploadFile] = File(...)):
    root = pasta_obra(obra)
    if not re.fullmatch(r"\d+(\.\d+)?", numero.strip()):
        raise HTTPException(400, "número do capítulo inválido (ex.: 12 ou 12.5)")
    cdir = root / "capitulos" / f"cap{chap_label(numero.strip())}"
    if (cdir / "input").exists():
        raise HTTPException(409, "esse capítulo já existe")
    lista = []; ja_existia = cdir.exists()
    for f in arquivos:
        b = await f.read()
        if f.filename.lower().endswith((".cbz", ".zip")):
            try:
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    lista += [(Path(n).name, z.read(n)) for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
            except Exception:
                raise HTTPException(400, f"não consegui abrir {f.filename}: arquivo corrompido ou com senha")
        else:
            lista.append((f.filename, b))
    try:
        n = _salvar_imagens(cdir / "input", lista)
    except Exception:            # nada pela metade: senão a nova tentativa diria "já existe"
        shutil.rmtree(cdir / "input" if ja_existia else cdir, ignore_errors=True); raise
    bp = root / "biblia.json"; bib = _json(bp, {}); adivinhou = tira.definir(bib, cdir)
    if adivinhou:
        gravar(bp, json.dumps(bib, ensure_ascii=False, indent=1))
    return {"id": cdir.name, "paginas": n, "formato": bib.get("formato", PAGINA), "adivinhou": adivinhou}


@app.delete("/api/obras/{obra}/capitulos/{cap}")
def apagar_capitulo(obra: str, cap: str):
    shutil.rmtree(pasta_cap(obra, cap)); return {"ok": True}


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
    return fila.enfileirar(Job(root.name, _serie(root), caps, prov, bool(d.get("pular_extracao"))))


def _serie(root):
    return _json(root / "biblia.json", {}).get("series", root.name)


def _job(jid) -> Job:
    if jid not in JOBS:
        raise HTTPException(404, "tarefa não encontrada")
    return JOBS[jid]


@app.get("/api/jobs")
def jobs():
    return [j.info() for j in JOBS.values()][-30:]


@app.get("/api/jobs/{jid}")
def job(jid: str):
    return _job(jid).info()


@app.post("/api/jobs/{jid}/cancelar")
def cancelar(jid: str):
    return fila.cancelar(_job(jid))


@app.post("/api/jobs/{jid}/retomar")
def retomar(jid: str):
    j = _job(jid); raiz = pasta_obra(j.obra)
    if not all((raiz / "capitulos" / c / "input").exists() for c in j.caps[j.feitos:]):
        raise HTTPException(409, "um capítulo desta tarefa foi apagado")
    return fila.retomar(j)


# ------------------------------------------------------------------ editor
def _formato_cap(cdir, bib):
    """O formato em que o capítulo foi lido; antes disso, o da obra."""
    return _json(cdir / "work" / "documento.json", {}).get("tipo") or bib.get("formato", PAGINA)


@app.get("/api/obras/{obra}/cap/{cap}")
def capitulo(obra: str, cap: str):
    from PIL import Image
    cdir = pasta_cap(obra, cap); work = cdir / "work"
    rel = _json(cdir / "output" / "relatorio.json", {})
    trad = {(t["page"], t["id"]): t for t in _json(work / "traducao.json", [])}
    if not trad:                                    # capítulos antigos: lê o cache da IA
        for f in sorted(work.glob("llm_bloco_*.json")) + sorted(work.glob("llm_extra_*.json")):
            for t in _json(f, {}).get("items", []):
                trad[(str(t["page"]), t["id"])] = t
    rep = {(r["page"], r["id"]): r for r in rel.get("items", []) if "id" in r}
    qa = {}
    for r in rel.get("items", []):
        if "qa" in r:
            qa.setdefault(r["page"], []).append(r["qa"])
    rev = revisao.ler(work)
    paginas = []
    for img in sorted(p for p in (cdir / "input").glob("*") if p.suffix.lower() in IMG_EXT):
        pg = img.stem; dj = _json(work / f"{pg}.json", {})
        W, H = dj.get("size") or Image.open(img).size
        itens = []
        for it in dj.get("items", []):
            k = (pg, it["id"]); t = trad.get(k, {}); r = rep.get(k, {}); ed = rev["itens"].get(f"{pg}#{it['id']}", {})
            itens.append({"id": it["id"], "tipo": it["kind"], "box": it["box"], "balao": it.get("bubble"),
                          "ocr": t.get("ocr_fixed") or it["ocr"], "ocr_bruto": it["ocr"],
                          "traducao": t.get("translation_ia", t.get("translation", "")) if t.get("humano") else t.get("translation", ""), "curta": t.get("short", ""), "acao": t.get("action", "translate" if t else "pendente"),
                          "confianca": t.get("confidence"), "nota_ia": t.get("note", ""), "sfx": bool(t.get("is_sfx")),
                          "lint": t.get("lint") or r.get("lint") or [], "coube": r.get("fit"), "revisar": bool(r.get("review")),
                          "fonte": ed.get("font") or t.get("font") or r.get("font"), "tamanho": r.get("size"), "usado": r.get("used"),
                          "estado": ed.get("estado") or ("rascunho" if not t else "traduzido"), "humano": bool(t.get("humano")),
                          "editado": {c: ed[c] for c in ("translation", "short", "action", "ocr_fixed", "font") if c in ed},
                          "nota": ed.get("nota", ""), "comentarios": ed.get("comentarios", [])})
        paginas.append({"id": pg, "w": W, "h": H, "itens": itens, "qa": qa.get(pg, []),
                        "traduzida": (cdir / "output" / f"{pg}.png").exists(),
                        "aprovada": bool(rev["paginas"].get(pg, {}).get("aprovada")),
                        "v": int(max((p.stat().st_mtime for p in [cdir / "output" / f"{pg}.png"] if p.exists()), default=0))})
    bib = _json(pasta_obra(obra) / "biblia.json", {})
    return {"obra": obra, "nome": bib.get("series", obra), "cap": cap, "numero": cap[3:], "lang": bib.get("lang", "en"),
            "to": bib.get("lang_dst", "pt-br"), "glossario": bib.get("glossary", []), "resumo": rel.get("summary", ""),
            "formato": _formato_cap(cdir, bib), "paginas": paginas, "qc": rev["qc"], "historico": rev["historico"][-50:],
            "pendentes": [p.name for p in work.glob("pendente_*.json")]}


@app.get("/api/obras/{obra}/cap/{cap}/img/{tipo}/{pg}.png")
def imagem(obra: str, cap: str, tipo: str, pg: str):
    if tipo not in ("input", "output") or not re.fullmatch(r"\d{3}", pg):
        raise HTTPException(400, "inválido")
    f = pasta_cap(obra, cap) / tipo / f"{pg}.png"
    if not f.exists():
        raise HTTPException(404, "página ainda não traduzida")
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@app.put("/api/obras/{obra}/cap/{cap}/itens/{pg}/{iid}")
async def editar_item(obra: str, cap: str, pg: str, iid: int, req: Request):
    d = await req.json()
    ok = {k: v for k, v in d.items() if k in ("translation", "short", "action", "ocr_fixed", "font", "estado", "nota", "comentario")}
    if ok.get("action") not in (None, "translate", "keep"):
        raise HTTPException(400, "ação inválida")
    if ok.get("estado") not in (None, "rascunho", "traduzido", "revisado", "aprovado"):
        raise HTTPException(400, "estado inválido")
    if ok.get("font") and ok["font"] not in {f.name for f in FONTS.glob("*.ttf")}:
        raise HTTPException(400, "fonte não encontrada")
    work = pasta_cap(obra, cap) / "work"
    it = revisao.editar(work, pg, iid, ok, autor=config.ler_cfg().get("papel", "você"))
    return {**it, "pagina_aprovada": bool(revisao.ler(work)["paginas"].get(pg, {}).get("aprovada"))}


@app.post("/api/obras/{obra}/cap/{cap}/qc")
async def novo_qc(obra: str, cap: str, req: Request):
    work = pasta_cap(obra, cap) / "work"; d = await req.json(); rv = revisao.ler(work)
    q = {"id": max([x["id"] for x in rv["qc"]] + [0]) + 1, "page": str(d.get("page")), "x": float(d.get("x", 50)), "y": float(d.get("y", 50)),
         "categoria": d.get("categoria", "texto"), "gravidade": d.get("gravidade", "media"), "texto": d.get("texto", ""),
         "estado": "aberto", "quando": time.strftime("%Y-%m-%d %H:%M")}
    rv["qc"].append(q); revisao.salvar(work, rv)
    return q


@app.put("/api/obras/{obra}/cap/{cap}/qc/{qid}")
async def editar_qc(obra: str, cap: str, qid: int, req: Request):
    work = pasta_cap(obra, cap) / "work"; d = await req.json(); rv = revisao.ler(work)
    for q in rv["qc"]:
        if q["id"] == qid:
            q.update({k: v for k, v in d.items() if k in ("estado", "texto", "categoria", "gravidade")})
            revisao.salvar(work, rv); return q
    raise HTTPException(404, "apontamento não encontrado")


@app.delete("/api/obras/{obra}/cap/{cap}/qc/{qid}")
def apagar_qc(obra: str, cap: str, qid: int):
    work = pasta_cap(obra, cap) / "work"; rv = revisao.ler(work)
    rv["qc"] = [q for q in rv["qc"] if q["id"] != qid]; revisao.salvar(work, rv)
    return {"ok": True}


@app.post("/api/obras/{obra}/cap/{cap}/paginas/{pg}/aprovar")
async def aprovar(obra: str, cap: str, pg: str, req: Request):
    work = pasta_cap(obra, cap) / "work"; d = await req.json(); rv = revisao.ler(work)
    rv["paginas"].setdefault(pg, {})["aprovada"] = bool(d.get("aprovada", True)); revisao.salvar(work, rv)
    return rv["paginas"][pg]


@app.post("/api/obras/{obra}/cap/{cap}/renderizar")
async def renderizar(obra: str, cap: str, req: Request):
    pasta_cap(obra, cap); root = pasta_obra(obra); d = await req.json()
    pags = [p for p in d.get("paginas", []) if re.fullmatch(r"\d{3}", p)]
    prov = sistema()["provedor_padrao"]
    return fila.enfileirar(Job(root.name, _serie(root), [cap], prov, True, pags or None, tipo="redesenhar"))


# ------------------------------------------------------------------ exportar
@app.get("/api/obras/{obra}/cap/{cap}/exportar")
def exportar(obra: str, cap: str):
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); tag = f"Cap. {chap_label(cap[3:])} "
    novo = max((p.stat().st_mtime for p in (cdir / "output").glob("*.png")), default=0)
    tipos = {".cbz": "CBZ", ".pdf": "PDF de prova", ".zip": "Fatias em JPG"}
    arquivos = [{"nome": f.name, "tipo": tipos[f.suffix], "tamanho": f.stat().st_size,
                 "quando": f.stat().st_mtime, "desatualizado": f.stat().st_mtime < novo} for f in sorted(root.iterdir()) if f.suffix in tipos and tag in f.name]
    r = _resumo_cap(cdir); cap_d = capitulo(obra, cap)
    nao_coube = sum(1 for p in cap_d["paginas"] for i in p["itens"] if i["coube"] is False)
    checks = [
        {"ok": r["pendentes"] == 0, "texto": "Todos os blocos traduzidos", "detalhe": f'{r["pendentes"]} bloco(s) pendente(s)' if r["pendentes"] else ""},
        {"ok": r["revisar"] == 0, "texto": "Textos marcados para revisão resolvidos", "detalhe": f'{r["revisar"]} para conferir' if r["revisar"] else ""},
        {"ok": nao_coube == 0, "texto": "Todo texto cabe no balão", "detalhe": f"{nao_coube} não coube" if nao_coube else ""},
        {"ok": r["qc_abertos"] == 0, "texto": "Apontamentos de QC fechados", "detalhe": f'{r["qc_abertos"]} aberto(s)' if r["qc_abertos"] else ""},
        {"ok": r["aprovadas"] >= r["paginas"] > 0, "texto": "Páginas aprovadas", "detalhe": f'{r["aprovadas"]} de {r["paginas"]}'},
    ]
    return {"arquivos": arquivos, "checks": checks, "pasta": str(root), "paginas": r["paginas"],
            "fatias": [{"id": k, "nome": v["nome"], "texto": v["texto"]} for k, v in tira.SAIDAS.items()] if cap_d["formato"] == TIRA else [],
            "credito": _json(root / "biblia.json", {}).get("credito", "")}


@app.post("/api/obras/{obra}/cap/{cap}/fatias/{saida}")
def gerar_fatias(obra: str, cap: str, saida: str):
    """Corta o capítulo traduzido no tamanho da plataforma, sem partir balão, e guarda o .zip na pasta da obra."""
    root = pasta_obra(obra); cdir = pasta_cap(obra, cap); bib = _json(root / "biblia.json", {})
    if saida not in tira.SAIDAS:
        raise HTTPException(400, "formato de saída desconhecido")
    faltam = [p.stem for p in (cdir / "input").glob("*.png") if not (cdir / "output" / p.name).exists()]
    if faltam:
        raise HTTPException(409, "traduza o capítulo inteiro antes de exportar as fatias")
    dest = root / (f"{safe(bib.get('series', root.name))} - Cap. {chap_label(cap[3:])} [{ROTULO.get(bib.get('lang_dst', 'pt-br'), '?')}]"
                   f" - {tira.SAIDAS[saida]['nome']}.zip")
    return {"arquivo": dest.name, **tira.fatiar(cdir, saida, dest)}


@app.get("/api/obras/{obra}/arquivo/{nome}")
def baixar(obra: str, nome: str):
    f = _dentro(pasta_obra(obra) / nome, lib())
    if not f.is_file():
        raise HTTPException(404, "arquivo não encontrado")
    return FileResponse(f, filename=f.name)


@app.get("/api/obras/{obra}/cap/{cap}/png.zip")
def zip_png(obra: str, cap: str):
    cdir = pasta_cap(obra, cap); buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in sorted((cdir / "output").glob("*.png")):
            z.write(f, f.name)
    from fastapi.responses import Response
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{safe(obra)} - {cap}.zip"'})


@app.post("/api/obras/{obra}/abrir-pasta")
def abrir_pasta(obra: str):
    p = str(pasta_obra(obra))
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
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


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
    url = f"http://localhost:{a.porta}/"
    print(f"Kuroko rodando em {url}  (biblioteca: {lib()})  Ctrl+C para sair")
    if not a.sem_navegador:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=a.porta, log_level="warning")


if __name__ == "__main__":
    main()
