"""Bíblia da obra (biblia.json): resumos por capítulo.

Cada capítulo tem um resumo só, trocado quando ele é refeito. Até a versão 0.2 cada redesenho acrescentava
uma cópia; ao abrir uma bíblia antiga as cópias saem e os capítulos são recuperados dos relatórios.
"""
import json
from pathlib import Path


def _ordem(cap):
    try:
        return (1, float(cap))
    except (TypeError, ValueError):
        return (0, 0.0)          # sem número: antes de todos


def arrumar(bible: dict, root: Path):
    """Converte resumos soltos (texto) para {"cap", "resumo"}, sem repetição."""
    velhos = [s for s in bible.get("summaries", []) if isinstance(s, str)]
    if not velhos:
        return bible
    novos = {s["cap"]: s["resumo"] for s in bible["summaries"] if isinstance(s, dict)}
    for rel in sorted(Path(root).glob("capitulos/cap*/output/relatorio.json")):
        try:
            t = json.loads(rel.read_text(encoding="utf-8")).get("summary")
        except (OSError, ValueError):
            continue
        if t:
            novos.setdefault(rel.parents[1].name[3:], t)
    soltos = [t for t in dict.fromkeys(velhos) if t.strip() and t not in novos.values()]
    bible["summaries"] = [{"cap": "", "resumo": t} for t in soltos] \
        + [{"cap": c, "resumo": t} for c, t in sorted(novos.items(), key=lambda x: _ordem(x[0]))]
    return bible


def guardar_resumo(bible: dict, cap: str, texto: str):
    if not (texto or "").strip():
        return
    r = [s for s in bible.get("summaries", []) if not (isinstance(s, dict) and s["cap"] == cap)]
    r.append({"cap": cap, "resumo": texto})
    bible["summaries"] = sorted(r, key=lambda s: _ordem(s["cap"] if isinstance(s, dict) else ""))


def para_ia(bible: dict, cap: str, n=3):
    """Cópia da bíblia com os resumos dos n capítulos anteriores a cap (nunca o próprio nem os seguintes)."""
    ant = []
    for s in bible.get("summaries", []):
        if isinstance(s, str):
            ant.append(s)
        elif s["cap"] != cap and (_ordem(s["cap"])[0] == 0 or _ordem(s["cap"]) < _ordem(cap) or _ordem(cap)[0] == 0):
            ant.append(s["resumo"])
    return {**bible, "summaries": ant[-n:]}


def juntar(arquivo: Path, antes: dict, depois: dict) -> dict:
    """O que gravar no fim de um capítulo quando a pessoa mexeu na bíblia pela tela durante a tradução: vale o que ela
    gravou, mais o que o capítulo aprendeu. antes = como estava no começo; depois = com o que foi aprendido."""
    try:
        agora = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return depois
    if agora == antes:
        return depois
    out = {**agora, **{k: v for k, v in depois.items() if k != "glossary" and v != antes.get(k) and agora.get(k) == antes.get(k)}}
    termo = lambda g: g["term"].strip().lower()
    tinha = {termo(g) for b in (antes, agora) for g in b.get("glossary", [])}         # apagado pela pessoa não volta
    out["glossary"] = agora.get("glossary", []) + [g for g in depois.get("glossary", []) if termo(g) not in tinha]
    return out
