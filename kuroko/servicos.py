"""IAs por chave de API: qualquer serviço compatível com a API da OpenAI (POST /chat/completions, GET /models).

Os conhecidos só pedem a chave e o modelo; "outra" aceita o endereço de qualquer serviço do mesmo formato. Cada serviço
aceita um jeito de pedir JSON e um tamanho de resposta: o pedido começa pelo mais seguro (schema) e se ajusta pelo que o
servidor recusar. O jeito que funcionou fica guardado enquanto o programa está aberto.
A chave fica no cofre (config.py); o config.json guarda só quais serviços existem e o endereço da "outra".
"""
import ipaddress, json, os, re, time
from urllib.parse import urlsplit

from . import config

# id: (nome, endereço, onde criar a chave)
SERVICOS = {
    "nvidia": ("NVIDIA", "https://integrate.api.nvidia.com/v1", "build.nvidia.com"),
    "openai": ("OpenAI (chave)", "https://api.openai.com/v1", "platform.openai.com/api-keys"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", "console.groq.com/keys"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1", "platform.deepseek.com/api_keys"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1", "console.mistral.ai"),
    "cerebras": ("Cerebras", "https://api.cerebras.ai/v1", "cloud.cerebras.ai"),
    "together": ("Together", "https://api.together.ai/v1", "api.together.ai"),
    "outra": ("Outro serviço", "", ""),
}
VAR = {i: f"KUROKO_CHAVE_{i.upper()}" for i in SERVICOS}          # nomes próprios: uma OPENAI_API_KEY do sistema não entra sem a pessoa pedir
SEM_CHAVE = "sem-chave"
NAO_TRADUZ = re.compile(r"embed|rerank|whisper|tts|speech|audio|image|guard|moderation|ocr|transcri|reward|safety|pii|detect|video", re.I)
TAMANHOS = (16000, 8192, 4096)
_JEITO = {}


def configurados():
    return {i: v for i, v in (config.ler_cfg().get("servicos") or {}).items() if i in SERVICOS}


def conferir_url(url):
    """Endereço da "outra", sem barra no fim. http só nesta máquina ou na rede local: pela internet a chave iria aberta."""
    url = str(url or "").strip().rstrip("/").removesuffix("/chat/completions"); u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.query or u.fragment or re.search(r"\s", url):
        raise ValueError("endereço inválido: use algo como https://api.exemplo.com/v1")
    if u.scheme == "http" and u.hostname != "localhost":
        try:
            perto = ipaddress.ip_address(u.hostname).is_private
        except ValueError:
            perto = False
        if not perto:
            raise ValueError("use https: sem ele, a chave viajaria aberta pela internet")
    return url


def conferir_chave(chave):
    chave = str(chave or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{6,600}", chave):
        raise ValueError("chave inválida: confira se copiou inteira, sem espaços")
    return chave


def url_de(sid):
    return SERVICOS[sid][1] or conferir_url(configurados().get(sid, {}).get("url"))


def _cabeca(chave):
    return {"Authorization": f"Bearer {chave}"} if chave and chave != SEM_CHAVE else {}


def _recusa(sid, r):
    """Mensagem para a chave que o serviço não aceitou."""
    return RuntimeError(f"{SERVICOS[sid][0]} não aceitou a chave (HTTP {r.status_code}): {' '.join(r.text.split())[:200]}")


def listar(sid, url=None, chave=None):
    """Modelos que servem para texto. A NVIDIA responde a lista até sem chave: quem confere a chave é o Testar."""
    import httpx
    r = httpx.get((url or url_de(sid)) + "/models", headers=_cabeca(chave or os.environ.get(VAR[sid])), timeout=20)
    if r.status_code in (401, 403):
        raise _recusa(sid, r)
    r.raise_for_status(); d = r.json(); ms = d.get("data") if isinstance(d, dict) else d
    return sorted({m["id"] for m in ms or [] if isinstance(m, dict) and isinstance(m.get("id"), str) and not NAO_TRADUZ.search(m["id"])}, key=str.lower)


def _menos(jeito):
    """Próximo jeito de pedir JSON, do mais seguro ao mais simples. False quando não há mais."""
    prox = {"schema": "json", "json": "texto"}.get(jeito["formato"])
    jeito["formato"] = prox or jeito["formato"]
    return bool(prox)


def _ajustar(jeito, texto):
    """O servidor recusou o pedido (400, 413 ou 422): muda uma coisa, pelo que ele disse. False = nada mais a tentar."""
    if "max_completion_tokens" in texto and jeito["campo"] == "max_tokens":
        jeito["campo"] = "max_completion_tokens"; return True
    if re.search(r"max_(?:completion_)?tokens|context length|maximum[^.]{0,40}tokens|too large|tokens per minute|TPM", texto, re.I) and jeito["max"] > TAMANHOS[-1]:
        jeito["max"] = next(t for t in TAMANHOS if t < jeito["max"]); return True
    return _menos(jeito)


def pedir(content, sid, system, schema):
    import httpx
    from .limites import LimiteIA, volta_de
    from .llm import STATS, _parse_json, _to_openai, _uso
    nome, chave, modelo = SERVICOS[sid][0], os.environ.get(VAR[sid]), os.environ.get(f"MANGA_{sid.upper()}_MODEL")
    if not chave:
        raise RuntimeError(f"falta a chave de {nome}: cole em Ajustes > Quem traduz")
    if not modelo:
        raise RuntimeError(f"escolha o modelo de {nome} em Ajustes > Quem traduz")
    url = url_de(sid); jeito = _JEITO.setdefault((url, modelo), {"formato": "schema", "campo": "max_tokens", "max": TAMANHOS[0]})
    tries = int(os.environ.get("MANGA_TRIES", "2")); erro = ""; falhas = cheias = 0
    pausa = float(os.environ.get("MANGA_RETRY_WAIT", "8"))
    for _ in range(12):
        fmt = jeito["formato"]; regra = system if fmt == "schema" else f"{system}\n\nResponda só com um JSON que siga este schema:\n{json.dumps(schema, ensure_ascii=False, separators=(',', ':'))}"
        corpo = {"model": modelo, jeito["campo"]: jeito["max"], "messages": [{"role": "system", "content": regra}, {"role": "user", "content": "\n\n".join(b["text"] for b in _to_openai(content, False))}]}
        if fmt != "texto":
            corpo["response_format"] = {"type": "json_schema", "json_schema": {"name": "traducao", "strict": True, "schema": schema}} if fmt == "schema" else {"type": "json_object"}
        t = time.time()
        try:
            r = httpx.post(url + "/chat/completions", headers=_cabeca(chave), json=corpo, timeout=float(os.environ.get("MANGA_TIMEOUT", "900")))
        except httpx.HTTPError as e:
            erro = f"{type(e).__name__} {e}"; falhas += 1
            if falhas >= tries:
                break
            time.sleep(pausa); continue
        texto = r.text[:1500]; erro = f"HTTP {r.status_code} {' '.join(texto.split())[:300]}"
        if r.status_code in (401, 403):
            raise _recusa(sid, r)
        if r.status_code in (402, 429):
            cheias += 1; volta = volta_de(texto)
            if not volta and re.fullmatch(r"\d+(\.\d+)?", r.headers.get("retry-after", "")):
                volta = time.time() + float(r.headers["retry-after"])
            falta = (volta or 0) - time.time()
            if r.status_code == 402 or falta > 65 or cheias >= (1 if tries == 1 else 4):
                raise LimiteIA(sid, erro, volta)
            print(f"[llm] {nome}: limite por minuto, esperando", flush=True); time.sleep(falta + 1 if falta > 0 else pausa * cheias); continue
        if r.status_code in (400, 413, 422):
            if _ajustar(jeito, texto):
                continue
            break
        if r.status_code != 200:
            falhas += 1
            if falhas >= tries or r.status_code == 404:
                break
            time.sleep(pausa * falhas); continue
        u = {}
        try:
            d = r.json(); u = d.get("usage") or {}
            data = _parse_json(re.sub(r"<think>.*?</think>", "", d["choices"][0]["message"].get("content") or "", flags=re.S))
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("sem a lista de falas")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:      # veio, mas não serve: os tokens foram gastos mesmo assim
            STATS["falhas"] += 1; STATS["in_falhas"] += u.get("prompt_tokens") or 0; STATS["out_falhas"] += u.get("completion_tokens") or 0
            erro = f"JSON inválido ({e})"; falhas += 1
            if not _menos(jeito) and falhas >= tries:
                break
            continue
        _uso(u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0, modelo, time.time() - t)
        return data
    _JEITO.pop((url, modelo), None)
    raise RuntimeError(f"{nome} ({modelo}) falhou: {erro}")
