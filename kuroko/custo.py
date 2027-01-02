"""Quanto uma tradução deve custar e quanto custou, em dólar. Só para quem paga por uso (chave da Anthropic ou do
OpenRouter): assinatura gasta o limite do plano, e modelo local não custa nada.

A previsão usa o gasto real por página dos capítulos já traduzidos com o mesmo modelo; sem histórico, a média medida.
"""
import json
from functools import lru_cache
from pathlib import Path

from .servicos import SERVICOS

# US$ por milhão de tokens (entrada, saída), novembro de 2026: https://claude.com/pricing
PRECOS = {"claude-opus-5-5": (4, 20), "claude-opus-5": (5, 25), "claude-sonnet-5-5": (2, 10), "claude-sonnet-5": (2, 10),
          "claude-haiku-5-5": (.1, .5), "claude-haiku-4-5": (1, 5), "claude-fable-5-2": (8, 40)}
POR_PAGINA, POR_PAGINA_ESC = (1000, 300), (150, 40)        # tokens por página, com folga: blocos e escalonamento com imagem
TIPO = {"anthropic": "api", "openrouter": "api", "gemini": "chave", "local": "local", "manual": "manual"}      # os outros: plano
TIPO.update(dict.fromkeys(SERVICOS, "api"))


def preco(modelo: str):
    """(entrada, saída) por milhão de tokens, ou None. O nome pode vir com a data no fim."""
    for m in sorted(PRECOS, key=len, reverse=True):
        if modelo == m or modelo.startswith(m + "-20"):
            return PRECOS[m]
    return None


@lru_cache(None)
def _openrouter():
    import httpx
    d = httpx.get("https://openrouter.ai/api/v1/models", timeout=10).json()["data"]
    return {m["id"]: (float(m["pricing"]["prompt"]) * 1e6, float(m["pricing"]["completion"]) * 1e6) for m in d if m.get("pricing")}


def usd(p, entrada, saida):
    return (p[0] * entrada + p[1] * saida) / 1e6 if p else None


def _historico(lib: Path, modelo):
    """Dólar por página nos capítulos que este modelo traduziu por inteiro, ou None."""
    pg = total = 0
    for f in Path(lib).glob("*/capitulos/cap*/output/metricas.json"):
        try:
            m = json.loads(f.read_text(encoding="utf-8")); ia = m["ia"]
            if ia.get("usd_total") and modelo in ia.get("modelos_total", []) and not ia["blocos_pendentes"]:
                pg += m["paginas"]; total += ia["usd_total"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return total / pg if pg else None


def sem_resposta(cdir: Path) -> int:
    """Quantas páginas do capítulo ainda precisam da IA. As outras saem do que já foi respondido, sem gastar."""
    from . import economia, paginas, revisao
    try:
        lang = json.loads((cdir.parents[1] / "biblia.json").read_text(encoding="utf-8")).get("lang") or "en"
    except (OSError, ValueError):
        lang = "en"
    work = cdir / "work"; feitas = set(revisao.prontos(revisao.ler(work)))                 # (página, id): resposta pela metade ainda custa
    for f in (*work.glob("llm_bloco_*.json"), *work.glob("llm_extra_*.json"), *work.glob("respostas.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8")); feitas |= {(str(r["page"]), r["id"]) for r in (d if isinstance(d, list) else d.get("items", []))}
        except (OSError, ValueError, KeyError):
            continue
    n = 0
    for p in paginas.nomes(cdir):
        try:
            n += any((p, it["id"]) not in feitas and not economia.de_graca(p, it, lang=lang) for it in json.loads((work / f"{p}.json").read_text(encoding="utf-8"))["items"])
        except (OSError, ValueError, KeyError):
            n += 1                                      # ainda não lida
    return n


def estimar(lib: Path, cdirs, provedor: str) -> dict:
    """{"paginas", "tipo": api|chave|plano|local|manual, "usd" (None = sem preço conhecido), "medido"}"""
    from . import config, llm
    n = sum(map(sem_resposta, cdirs)); tipo = TIPO.get(provedor, "plano"); r = {"paginas": n, "tipo": tipo, "usd": None, "medido": False}
    if tipo != "api" or not n or provedor in SERVICOS:          # preço de cada serviço: só no site dele
        return r
    escolhido = (config.ler_cfg().get("modelos") or {}).get(provedor)
    modelo = escolhido or (llm.ANTHROPIC_MODEL if provedor == "anthropic" else llm.OR_MODELS[0]); h = _historico(lib, modelo)
    if h:
        return {**r, "usd": h * n, "medido": True}
    if provedor == "anthropic":
        p, e = preco(modelo), preco(escolhido or llm.ANTHROPIC_MODEL_ESC)
    else:
        try:
            p = e = _openrouter().get(modelo)
        except Exception:                # sem internet ou resposta inesperada: fica sem previsão
            p = e = None
    return {**r, "usd": n * (usd(p, *POR_PAGINA) + usd(e, *POR_PAGINA_ESC))} if p and e else r
