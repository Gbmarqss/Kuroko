"""Provedores de IA que usam o login que a pessoa JÁ tem, sem chave de API do Kuroko.

  - "claude-code": roda o Claude Code oficial (`claude -p`) já logado pelo usuário. EXPERIMENTAL:
       a Anthropic cobra uso de ferramentas de terceiros como "uso extra" do plano; o Kuroko avisa
       antes. O Kuroko nunca lê, copia ou guarda o token: só chama o programa oficial.
  - "codex": roda o Codex CLI oficial (`codex exec`) logado com a conta do ChatGPT (`codex login`).
  - "antigravity": roda o Antigravity CLI oficial (`agy -p`) logado com a conta Google (`agy login`).
       Os termos do Antigravity permitem chamar a CLI em modo headless; proíbem usar o token dela fora
       do programa oficial, e o Kuroko não faz isso.
  - "gemini": chave gratuita do Google AI Studio (GEMINI_API_KEY), pela API compatível com OpenAI.

Cada chamada roda numa pasta vazia, sem ferramentas (nada de Bash/arquivos) e sem salvar sessão.
"""
import base64, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path

from .config import SEM_TERMINAL

CLAUDE_MODEL = os.environ.get("MANGA_CLAUDE_CODE_MODEL", "sonnet")
CLAUDE_MODEL_ESC = os.environ.get("MANGA_CLAUDE_CODE_MODEL_ESC", "opus")
CODEX_MODEL = os.environ.get("MANGA_CODEX_MODEL", "")          # vazio = o padrão do Codex
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_MODEL = os.environ.get("MANGA_GEMINI_MODEL", "gemini-2.5-flash")
TIMEOUT = float(os.environ.get("MANGA_TIMEOUT", "900"))


def binario(nome):
    """Caminho do programa oficial (claude/codex) ou None. MANGA_CLAUDE_BIN / MANGA_CODEX_BIN trocam."""
    return shutil.which(os.environ.get(f"MANGA_{nome.upper()}_BIN", nome))


def comando(b):
    """Início da linha de comando para rodar `b`.

    No Windows, o npm instala claude/codex como um .cmd, e o cmd.exe corta os argumentos na primeira quebra
    de linha e estraga as aspas do JSON. Então abrimos direto o programa que esse .cmd chamaria."""
    p = Path(b)
    if p.suffix.lower() not in (".cmd", ".bat"):
        return [b]
    alvos = re.findall(r'"%(?:~dp0|dp0%)\\?([^"]+\.(?:exe|js|cjs|mjs))"', p.read_text(encoding="utf-8", errors="replace"), re.I)
    for a in alvos:
        alvo = p.parent.joinpath(*re.split(r"[\\/]+", a))
        if alvo.name.lower() == "node.exe" or not alvo.exists():
            continue
        if alvo.suffix.lower() == ".exe":
            return [str(alvo)]
        node = p.parent / "node.exe"
        node = str(node) if node.exists() else shutil.which("node")
        if node:
            return [node, str(alvo)]
    raise RuntimeError(f"não sei abrir {b} com segurança no Windows: instale a versão oficial em .exe ou aponte "
                       f"MANGA_{p.stem.upper()}_BIN para ela")


_VERSOES = {}          # programa e data dele -> versão: abrir cada um só para perguntar levava segundos a cada tela


def versao(nome, esperar=True):
    """Versão do programa oficial ou None se não está instalado (ou não abre). esperar=False não abre nada: "" se ainda não sabe."""
    b = binario(nome)
    if not b:
        return None
    try:
        cmd = comando(b); chave = tuple((c, os.stat(c).st_mtime_ns) for c in cmd)
        if chave not in _VERSOES:
            if not esperar:
                return ""
            r = subprocess.run([*cmd, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", **SEM_TERMINAL, timeout=20)
            _VERSOES[chave] = (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr).strip() else "?"
        return _VERSOES[chave]
    except Exception:
        return None


def _env_limpo():
    """Ambiente sem chaves de API: com uma delas à vista, o programa oficial larga o login da pessoa e cobra da chave.
    Quem usa um endereço próprio (ANTHROPIC_BASE_URL) entra nele pelo ANTHROPIC_AUTH_TOKEN, que então fica."""
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY"):
        if k != "ANTHROPIC_AUTH_TOKEN" or not env.get("ANTHROPIC_BASE_URL") or env.get(k, "").startswith("dummy"):
            env.pop(k, None)
    return env


def _texto(content):
    return "\n\n".join(b["text"] for b in content if b["type"] == "text")


def _sem_alt(b):
    return {k: v for k, v in b.items() if k != "_alt"}


# ------------------------------------------------------------------ Claude Code
def call_claude_code(content, system, schema, escalate=False):
    from .limites import LimiteIA
    from .llm import _uso, _parse_json
    b = binario("claude")
    if not b:
        raise RuntimeError("Claude Code não encontrado: instale e rode `claude` uma vez para entrar na sua conta")
    model = CLAUDE_MODEL_ESC if escalate else CLAUDE_MODEL
    cmd = [*comando(b), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--model", model, "--system-prompt", system, "--json-schema", json.dumps(schema),
           "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    if os.environ.get("MANGA_CLAUDE_CODE_BUDGET"):
        cmd += ["--max-budget-usd", os.environ["MANGA_CLAUDE_CODE_BUDGET"]]
    msg = {"type": "user", "message": {"role": "user", "content": [_sem_alt(x) for x in content]}}
    t = time.time()
    with tempfile.TemporaryDirectory(prefix="kuroko-cc-") as cwd:
        r = subprocess.run(cmd, input=json.dumps(msg) + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace", **SEM_TERMINAL,
                           timeout=TIMEOUT, cwd=cwd, env=_env_limpo())
    res = barrado = None
    for linha in r.stdout.splitlines():
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        if ev.get("type") == "result":
            res = ev
        elif ev.get("type") == "rate_limit_event":
            lim = ev.get("rate_limit_info") or {}; barrado = lim if lim.get("status") == "rejected" else None
    if barrado and (not res or res.get("is_error")):          # com uso extra ligado, ele avisa e responde assim mesmo
        raise LimiteIA("claude-code", str((res or {}).get("result") or "")[:300], barrado.get("resetsAt"))
    if not res:
        raise RuntimeError(f"Claude Code não respondeu (código {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    if res.get("is_error"):
        raise RuntimeError(f"Claude Code: {str(res.get('result') or res.get('subtype'))[:300]}")
    data = res.get("structured_output") or _parse_json(res.get("result") or "")
    u = res.get("usage") or {}
    _uso(u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
         u.get("output_tokens", 0), f"claude-code:{model}", time.time() - t)
    return data


# ------------------------------------------------------------------ Codex (ChatGPT)
def call_codex(content, system, schema, escalate=False):
    from .llm import _uso, _parse_json
    b = binario("codex")
    if not b:
        raise RuntimeError("Codex CLI não encontrado: instale (npm i -g @openai/codex) e rode `codex login`")
    t = time.time()
    with tempfile.TemporaryDirectory(prefix="kuroko-codex-") as cwd:
        d = Path(cwd)
        (d / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
        prompt = system + "\n\n" + _texto(content) + "\n\nResponda só com o JSON pedido."
        cmd = [*comando(b), "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never",
               "--output-schema", str(d / "schema.json"), "--output-last-message", str(d / "resposta.json")]
        if CODEX_MODEL:
            cmd += ["--model", CODEX_MODEL]
        n = 0
        for x in content:
            if x["type"] == "image":
                n += 1
                f = d / f"recorte_{n:02d}.png"
                f.write_bytes(base64.b64decode(x["source"]["data"]))
                cmd += ["--image", str(f)]
        cmd.append("-")                         # prompt pela entrada padrão (sem limite de tamanho)
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", **SEM_TERMINAL, timeout=TIMEOUT, cwd=cwd, env=_env_limpo())
        saida = (d / "resposta.json").read_text(encoding="utf-8") if (d / "resposta.json").exists() else ""
    if r.returncode != 0 and not saida:
        raise RuntimeError(f"Codex falhou (código {r.returncode}): {(r.stderr or r.stdout)[-600:]}")
    data = _parse_json(saida or r.stdout)
    _uso(0, 0, f"codex:{CODEX_MODEL or 'padrão'}", time.time() - t)   # o Codex não informa tokens aqui
    return data


# ------------------------------------------------------------------ Antigravity (conta Google)
AGY_MODEL = os.environ.get("MANGA_AGY_MODEL", "")             # vazio = o padrão do Antigravity
AGY_MODEL_ESC = os.environ.get("MANGA_AGY_MODEL_ESC", "")


def call_antigravity(content, system, schema, escalate=False):
    """`agy -p` sem janela. A CLI não aceita imagem no modo headless: recortes viram a 2ª leitura do OCR.
    Não há opção para desligar ferramentas, então: pasta vazia, --sandbox e toda ação pede aprovação,
    que no modo headless é recusada automaticamente (comportamento documentado da CLI)."""
    from .llm import _uso, _parse_json
    b = binario("agy")
    if not b:
        raise RuntimeError("Antigravity CLI não encontrado: instale (antigravity.google/docs/install) e rode `agy login`")
    texto = system + "\n\n" + "\n\n".join(
        x["text"] if x["type"] == "text" else (x.get("_alt") or "(imagem omitida)") for x in content) \
        + "\n\nNão use ferramentas nem arquivos. Responda só com o JSON pedido."
    model = (AGY_MODEL_ESC if escalate else AGY_MODEL) or AGY_MODEL
    cmd = [*comando(b), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--json-schema", json.dumps(schema),
           "--sandbox", "--disable-slash-commands", "--settings", json.dumps({"toolPermission": "request-review"}),
           "--print-timeout", f"{int(TIMEOUT)}s"]
    if model:
        cmd += ["--model", model]
    t = time.time()
    with tempfile.TemporaryDirectory(prefix="kuroko-agy-") as cwd:
        r = subprocess.run(cmd, input=json.dumps({"event": "user", "message": {"content": texto}}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", errors="replace", **SEM_TERMINAL, timeout=TIMEOUT + 60, cwd=cwd, env=_env_limpo())
    res = None
    for linha in r.stdout.splitlines():
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        if ev.get("event") == "result":
            res = ev.get("result") or ev
    if not res:
        raise RuntimeError(f"Antigravity não respondeu (código {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    if res.get("status") != "SUCCESS":
        raise RuntimeError(f"Antigravity: {res.get('status')} {str(res.get('error') or '')[:300]}")
    data = res.get("structured_output") or _parse_json(res.get("response") or "")
    u = res.get("usage") or {}
    _uso(u.get("input_tokens", 0) + u.get("cache_read_tokens", 0), u.get("output_tokens", 0) + u.get("thinking_tokens", 0),
         f"antigravity:{model or 'padrão'}", time.time() - t)
    return data


# ------------------------------------------------------------------ Gemini (chave grátis do AI Studio)
def call_gemini(content, escalate=False):
    from .llm import _call_openrouter
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("falta GEMINI_API_KEY (crie grátis em aistudio.google.com/apikey)")
    model = os.environ.get("MANGA_GEMINI_MODEL_ESC", "gemini-2.5-pro") if escalate else GEMINI_MODEL
    return _call_openrouter(content, models=[model], max_tokens=32000,
                            endpoint=(GEMINI_URL + "/chat/completions", {"Authorization": f"Bearer {key}"}, True))
