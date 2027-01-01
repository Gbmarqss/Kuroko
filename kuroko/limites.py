"""Quanto do limite do plano já foi usado e quais modelos cada provedor oferece.

Só pergunta pelo caminho oficial de cada um, e nenhuma destas perguntas gasta a cota de tradução:
  - Claude Code: o comando `/usage` do próprio programa;
  - Codex: `codex app-server`, métodos account/rateLimits/read e model/list;
  - Antigravity: `agy usage` e `agy models`;
  - OpenRouter, Gemini e Anthropic: a API, com a chave que a pessoa guardou.
O Kuroko nunca lê o login guardado por esses programas.
"""
import json, os, re, subprocess, tempfile, threading, time
from datetime import datetime, timedelta

from . import provedores as pv
from .config import SEM_TERMINAL
from .servicos import SERVICOS

VALE, MINIMO = 300, 45          # s: por quanto tempo uma consulta serve, e o intervalo mínimo entre duas
ESPERA = 40
# variáveis que levam o modelo escolhido na tela até quem chama a IA (o escolhido vale também para os trechos difíceis)
VARIAVEIS = {"claude-code": ("MANGA_CLAUDE_CODE_MODEL", "MANGA_CLAUDE_CODE_MODEL_ESC"), "codex": ("MANGA_CODEX_MODEL",),
             "antigravity": ("MANGA_AGY_MODEL", "MANGA_AGY_MODEL_ESC"), "gemini": ("MANGA_GEMINI_MODEL", "MANGA_GEMINI_MODEL_ESC"),
             "openrouter": ("MANGA_LLM_MODELS",), "local": ("MANGA_LOCAL_MODEL",), "anthropic": ("MANGA_LLM_MODEL", "MANGA_LLM_MODEL_ESC")}
VARIAVEIS.update({i: (f"MANGA_{i.upper()}_MODEL",) for i in SERVICOS})
MODELO = re.compile(r"[A-Za-z0-9][\w.:/@+\-\[\]]{0,119}")          # vai para a linha de comando: nunca começa com "-"


NOME = {"claude-code": "Claude", "codex": "ChatGPT", "antigravity": "Gemini (Antigravity)", "gemini": "Gemini (AI Studio)", "openrouter": "OpenRouter",
        "anthropic": "Claude API", "local": "LLM local", **{i: s[0] for i, s in SERVICOS.items()}}


# ------------------------------------------------------------------ o limite acabou?
ACABOU = re.compile(r"hit your [^.\n]{0,30}limit|usage[ _-]?limit|limit (?:was |has been |is )?(?:reached|exceeded)|reached [^.\n]{0,30}limit|"
                    r"exceed(?:ed)? [^.\n]{0,60}(?:quota|limit)|out of (?:extra |included )?(?:usage|credits|quota)|quota[^.\n]{0,30}(?:exceeded|exhausted|reached)|"
                    r"resource[_ ]?exhausted|insufficient[_ ](?:credits?|quota|balance|funds)|credit balance is too low|requires more credits", re.I)
OUTRO = re.compile(r"not your usage limit|context (?:length|window)|(?:max(?:imum)?|output|input)[_ ](?:output[_ ])?tokens?|token limit|turn limit", re.I)
SEM_CREDITO = re.compile(r"credit balance is too low", re.I)
SEM_EXTRA = re.compile(r"out of (?:extra usage|usage credits)|(?:extra usage|usage credits) (?:is|are) required|requires (?:extra usage|usage credits)", re.I)
MESES = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


class LimiteIA(RuntimeError):
    """A cota acabou: pedir de novo não adianta. volta = quando ela se renova (segundos), se souber."""
    def __init__(self, prov, motivo="", volta=None):
        self.prov, self.motivo, self.volta = prov, motivo, volta
        if prov == "claude-code" and SEM_CREDITO.search(motivo):
            texto = "O Claude Code está usando uma conta de API sem crédito, e não o seu plano"
        elif prov == "claude-code" and SEM_EXTRA.search(motivo):
            texto = "O Claude pediu uso extra, e ele acabou ou está desligado na sua conta"
        else:
            texto = f"O limite de uso acabou ({NOME.get(prov, prov)})"
        super().__init__(texto + (f" e volta em {datetime.fromtimestamp(volta):%d/%m às %H:%M}" if volta else ""))

    def linha(self):
        """A linha do registro que a fila reconhece (fila.py)."""
        return f"[limite] {self} (volta={int(self.volta or 0)})"


def estourou(texto):
    """A mensagem de erro diz que a cota acabou? Pedido grande demais e servidor ocupado são outra coisa."""
    return bool(ACABOU.search(texto) or SEM_EXTRA.search(texto)) and not OUTRO.search(texto)


def volta_de(texto, agora=None):
    """Quando o limite volta, pelo que a mensagem diz: "resets 4pm", "try again in 3h 12m", "|1736500000". None se não diz."""
    agora = agora or time.time(); v = None
    if m := re.search(r"\|\s*(\d{10})\b", texto) or re.search(r"resets?_?at\W{1,4}(\d{10})\b", texto, re.I):
        v = int(m[1])
    elif m := re.search(r"(?:resets?|try again|available again|retry(?:delay)?)\b\W*(?:(?:in|at|on)\b)?(.{1,60})", texto, re.I | re.S):
        t = m[1]; partes = re.findall(r"(\d+(?:\.\d+)?)\s*(d|h|m|s)(?:ays?|ours?|rs?|in(?:ute)?s?|ec(?:ond)?s?)?(?![a-z])", t, re.I)
        h = re.search(r"(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b", t, re.I) or re.search(r"\b(\d{1,2}):(\d\d)()", t)
        d = re.search(r"\b(" + "|".join(MESES) + r")[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b", t, re.I)
        try:
            if h or d:                          # os programas mostram a hora no fuso deste computador
                q = datetime.fromtimestamp(agora).replace(second=0, microsecond=0, hour=0, minute=0)
                if h:
                    q = q.replace(hour=int(h[1]) % 12 + (12 if h[3].lower() == "p" else 0) if h[3] else int(h[1]), minute=int(h[2] or 0))
                if d:
                    q = q.replace(month=MESES[d[1].lower()], day=int(d[2]), year=int(d[3] or q.year))
                    if not d[3] and q.timestamp() < agora - 86400:
                        q = q.replace(year=q.year + 1)
                elif q.timestamp() <= agora:
                    q += timedelta(days=1)
                v = q.timestamp()
            elif partes:
                v = agora + sum(float(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u.lower()] for n, u in partes)
        except ValueError:
            pass
    return v if v and agora - 60 < v < agora + 40 * 86400 else None


def volta_do_plano(prov):
    """A mensagem não disse a hora: pergunta ao programa oficial (não gasta cota)."""
    return max((l["volta"] for l in uso(prov, agora=True)["linhas"] if (l["usado"] or 0) >= 99 and l["volta"] and l["volta"] > time.time()), default=None)


def _rodar(nome, args, entrada=None):
    b = pv.binario(nome)
    if not b:
        raise RuntimeError("programa não instalado")
    with tempfile.TemporaryDirectory(prefix="kuroko-uso-") as cwd:
        r = subprocess.run([*pv.comando(b), *args], input=entrada or "", capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=ESPERA, cwd=cwd, env=pv._env_limpo(), **SEM_TERMINAL)
    return r.stdout


def _quando(v):
    """Data ISO ou segundos -> segundos."""
    if isinstance(v, (int, float)):
        return v
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _linha(nome, usado, volta=None, texto=""):
    return {"nome": nome, "usado": max(0, min(100, round(usado))), "volta": _quando(volta) if volta else None, "texto": texto}


# ------------------------------------------------------------------ Claude Code
NOMES = {"session": "Sessão (5 h)", "weekly_all": "Semana", "current session": "Sessão (5 h)", "current week (all models)": "Semana"}


def _claude():
    fala, out = "", []
    for l in _rodar("claude", ["-p", "/usage", "--output-format", "stream-json", "--verbose", "--strict-mcp-config", "--no-session-persistence"]).splitlines():
        try:
            ev = json.loads(l)
        except ValueError:
            continue
        for x in ((ev.get("usage_report") or {}).get("rate_limits") or {}).get("limits") or []:
            alvo = ((x.get("scope") or {}).get("model") or {}).get("display_name")
            nome = NOMES.get(x.get("kind")) or ("Semana" if x.get("group") == "weekly" else str(x.get("kind") or "Limite"))
            out.append(_linha(f"{nome} · {alvo}" if alvo else nome, x.get("percent") or 0, x.get("resets_at")))
        if ev.get("type") == "result":
            fala = str(ev.get("result") or "")
    return out or _do_texto(fala)


def login_claude():
    """Por que o Claude Code não está no plano da pessoa, pelo `claude auth status` dele. "" se está, ou se não dá para saber."""
    try:
        d = json.loads(_rodar("claude", ["auth", "status"]))
    except Exception:                           # versão antiga, sem este comando
        return ""
    if d.get("loggedIn") is False:
        return "o Claude Code está sem login: abra um terminal, rode `claude` e use /login"
    if d.get("apiKeySource") or str(d.get("authMethod")).startswith("api_key"):
        return "o Claude Code está entrando por chave de API, e não pelo seu plano: abra um terminal, rode `claude` e use /login"
    return ""


def _do_texto(t):
    """Versões antigas só dão o texto: "Current session: 42% used · resets 3pm"."""
    out = []
    for l in t.splitlines():
        m = re.match(r"\W*(.+?):?\s+(\d+(?:\.\d+)?)% used\W*(?:resets?\s*(.*))?$", l.strip(), re.I)
        if m:
            out.append(_linha(NOMES.get(m[1].strip().lower(), m[1].strip()), float(m[2]), texto=(m[3] or "").strip()))
    return out


# ------------------------------------------------------------------ Codex
def _codex(metodo, params=None):
    b = pv.binario("codex")
    if not b:
        raise RuntimeError("programa não instalado")
    p = subprocess.Popen([*pv.comando(b), "app-server"], text=True, encoding="utf-8", errors="replace", stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=pv._env_limpo(), cwd=tempfile.gettempdir(), **SEM_TERMINAL)
    fim = threading.Timer(ESPERA, p.kill); fim.start()
    try:
        def manda(d):
            p.stdin.write(json.dumps(d) + "\n"); p.stdin.flush()

        def resposta(n):
            for l in p.stdout:
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                if d.get("id") == n and ("result" in d or "error" in d):
                    if "error" in d:
                        raise RuntimeError(str((d["error"] or {}).get("message"))[:200])
                    return d["result"]
            raise RuntimeError("o Codex fechou sem responder")
        manda({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "kuroko", "title": "Kuroko", "version": "1"}}}); resposta(1)
        manda({"method": "initialized"}); manda({"id": 2, "method": metodo, "params": params})
        return resposta(2)
    finally:
        fim.cancel(); p.kill()
        for f in (p.stdin, p.stdout):
            try:
                f.close()
            except OSError:
                pass
        p.wait()


def _janela(min_):
    return {300: "Sessão (5 h)", 10080: "Semana", 43200: "Mês"}.get(min_) or (f"{round(min_ / 1440)} dias" if min_ and min_ >= 2880 else f"{round(min_ / 60)} h" if min_ else "Limite")


def _uso_codex():
    r = _codex("account/rateLimits/read"); tudo = r.get("rateLimitsByLimitId") or {"": r.get("rateLimits") or {}}; out = []
    for s in filter(None, tudo.values()):
        extra = s.get("limitName") if len(tudo) > 1 else None
        for w in (s.get("primary"), s.get("secondary")):
            if w:
                nome = _janela(w.get("windowDurationMins")); out.append(_linha(f"{nome} · {extra}" if extra else nome, w.get("usedPercent") or 0, w.get("resetsAt")))
    return out


# ------------------------------------------------------------------ Antigravity
def _uso_agy():
    """Uma linha por limite: grupo, limite, quanto RESTA (em % ou contagem) e quando volta."""
    out = []
    for l in _rodar("agy", ["usage"]).splitlines():
        cs = [c.strip() for c in re.split(r"\s{2,}|\t|\s*\|\s*", l) if c.strip()]
        k = next((i for i, c in enumerate(cs) if re.search(r"\d\s*%|\d\s*/\s*\d", c)), None)
        if not k:                               # título, aviso ou linha sem nome
            continue
        if m := re.search(r"(\d+(?:\.\d+)?)\s*%", cs[k]):
            resta = float(m[1])
        else:
            a, b = map(int, re.search(r"(\d+)\s*/\s*(\d+)", cs[k]).groups()); resta = 100 * a / b if b else 0
        out.append(_linha(" · ".join(cs[:k]), 100 - resta, texto=re.sub(r"(?i)^resets?\s*(in|at)?\s*", "", " ".join(cs[k + 1:]))))
    return out


# ------------------------------------------------------------------ APIs
def _get(url, chave):
    import httpx
    r = httpx.get(url, headers={"Authorization": f"Bearer {os.environ.get(chave, '')}"}, timeout=12); r.raise_for_status()
    return r.json()


def _uso_openrouter():
    d = _get("https://openrouter.ai/api/v1/key", "OPENROUTER_API_KEY").get("data") or {}; lim = d.get("limit")
    if lim:
        return [_linha("Limite da chave", 100 * (1 - (d.get("limit_remaining") or 0) / lim), texto=f"restam US$ {d.get('limit_remaining') or 0:.2f}")]
    return [{"nome": "Gasto no mês", "usado": None, "volta": None, "texto": f"US$ {d.get('usage_monthly') or 0:.2f}"}]


USO = {"claude-code": _claude, "codex": _uso_codex, "antigravity": _uso_agy, "openrouter": _uso_openrouter}
_MEMO, _TRAVAS = {}, {}


def _trava(k):
    return _TRAVAS.setdefault(k, threading.Lock())


def uso(prov, agora=False):
    """{"linhas": [{nome, usado 0-100 ou None, volta, texto}], "quando", "erro", "informa"}. Guarda por alguns minutos."""
    if prov not in USO:
        return {"linhas": [], "quando": time.time(), "erro": "", "informa": False}
    with _trava(prov):
        v = _MEMO.get(prov); idade = time.time() - v["quando"] if v else 1e9
        if v and (idade < MINIMO or (not agora and not v.get("velho") and idade < VALE)):
            return v
        try:
            linhas, erro = USO[prov](), ""
            if not linhas:
                erro = (login_claude() if prov == "claude-code" else "") or "o programa não informou o limite deste plano"
        except Exception as e:
            linhas, erro = (v or {}).get("linhas", []), "não deu para consultar: " + (" ".join(str(e).split())[:160] or type(e).__name__)
        _MEMO[prov] = {"linhas": linhas, "quando": time.time(), "erro": erro, "informa": True}
        return _MEMO[prov]


def envelhecer(prov):
    """Houve uma chamada à IA: a próxima consulta busca o número novo."""
    if prov in _MEMO:
        _MEMO[prov]["velho"] = True


# ------------------------------------------------------------------ modelos
def _modelos(prov):
    if prov == "claude-code":                   # apelidos do próprio programa: apontam sempre para o mais novo de cada família
        return [("haiku", "Haiku (gasta menos)"), ("sonnet", "Sonnet"), ("opus", "Opus (gasta mais)"), ("fable", "Fable (gasta mais)")]
    if prov == "codex":
        return [(m["model"], m.get("displayName") or m["model"]) for m in _codex("model/list", {})["data"] if not m.get("hidden")]
    if prov == "antigravity":
        ls = [re.split(r"\s{2,}|\t", l.strip(), maxsplit=1) for l in _rodar("agy", ["models"]).splitlines()]
        return [(l[0], l[1].strip()) for l in ls if len(l) == 2 and MODELO.fullmatch(l[0])]
    if prov == "gemini":
        ids = [m["id"].removeprefix("models/") for m in _get(pv.GEMINI_URL + "/models", "GEMINI_API_KEY")["data"]]
        return [(i, i) for i in ids if i.startswith("gemini") and not re.search(r"embedding|tts|image|live|audio|robotics|computer", i)]
    if prov == "openrouter":
        ms = [m for m in _get("https://openrouter.ai/api/v1/models", "OPENROUTER_API_KEY")["data"] if "structured_outputs" in (m.get("supported_parameters") or [])]
        return sorted(((m["id"], m.get("name") or m["id"]) for m in ms), key=lambda m: m[1].lower())
    if prov in SERVICOS:
        from . import servicos
        return [(m, m) for m in servicos.listar(prov)]
    if prov == "anthropic":
        import anthropic
        return [(m.id, m.display_name) for m in anthropic.Anthropic().models.list(limit=50)]
    return []


def modelos(prov):
    with _trava("m:" + prov):
        v = _MEMO.get("m:" + prov)
        if v and time.time() - v["quando"] < (3600 if v["modelos"] else 30):
            return v
        try:
            ms, erro = [{"id": i, "nome": n} for i, n in _modelos(prov) if MODELO.fullmatch(i)], ""
        except Exception as e:
            ms, erro = [], " ".join(str(e).split())[:160] or type(e).__name__
        _MEMO["m:" + prov] = {"modelos": ms, "erro": erro, "quando": time.time()}
        return _MEMO["m:" + prov]


def ambiente(env, escolhidos):
    """Põe no ambiente o modelo escolhido na tela. O que já veio do sistema vale mais."""
    for prov, m in (escolhidos or {}).items():
        for var in VARIAVEIS.get(prov, ()):
            if m:
                env.setdefault(var, m)
