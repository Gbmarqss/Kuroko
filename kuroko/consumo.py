"""Caderno de consumo da IA: uma linha por pedido, só neste computador (uso-ia.jsonl, na pasta de configuração).

Guarda quem respondeu, tokens, tempo e custo. Nunca guarda o texto do mangá nem a resposta.
"""
import json, threading, time
from datetime import datetime

from . import config

LIMITE = 2_000_000          # bytes: passou disso, fica só a metade mais nova
ONDE = {"texto": ""}        # obra e capítulo em andamento neste processo (batch.py)
_TRAVA = threading.Lock(); _MEMO = {}


def arquivo():
    return config.pasta_config() / "uso-ia.jsonl"


def anotar(prov, modelo="", entrada=0, saida=0, seg=0.0, usd=0.0, imagens=0, ok=True, limite=False):
    d = {"t": round(time.time()), "ia": prov, "modelo": modelo or "", "in": entrada, "out": saida, "seg": round(seg, 1), "usd": round(usd or 0, 6),
         "img": imagens, "ok": ok, "onde": ONDE["texto"], **({"limite": True} if limite else {})}
    try:
        with _TRAVA:
            f = arquivo()
            if f.exists() and f.stat().st_size > LIMITE:
                ls = f.read_text(encoding="utf-8", errors="replace").splitlines(); f.write_text("\n".join(ls[len(ls) // 2:]) + "\n", encoding="utf-8")
            with f.open("a", encoding="utf-8") as s:
                s.write(json.dumps(d, ensure_ascii=False) + "\n")
    except OSError:
        pass                # sem espaço ou sem permissão: o consumo é informação, não pode parar a tradução


def _ler():
    f = arquivo()
    try:
        st = f.stat(); k = (str(f), st.st_mtime_ns, st.st_size)
    except OSError:
        return []
    if _MEMO.get("k") != k:
        out = []
        for l in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(l)
                if isinstance(d, dict) and isinstance(d.get("t"), (int, float)):
                    out.append(d)
            except ValueError:
                continue
        _MEMO.update(k=k, v=out)
    return _MEMO["v"]


def _soma(ls):
    return {"pedidos": len(ls), "falhas": sum(not d.get("ok") for d in ls), "in": sum(d.get("in") or 0 for d in ls), "out": sum(d.get("out") or 0 for d in ls),
            "seg": round(sum(d.get("seg") or 0 for d in ls)), "usd": round(sum(d.get("usd") or 0 for d in ls), 4), "img": sum(d.get("img") or 0 for d in ls)}


def resumo():
    ls = _ler(); hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    de_hoje = [d for d in ls if d["t"] >= hoje]; por = {}
    for d in de_hoje:
        por.setdefault((d.get("ia"), d.get("modelo") or ""), []).append(d)
    return {"hoje": _soma(de_hoje), "semana": _soma([d for d in ls if d["t"] >= hoje - 6 * 86400]),
            "modelos": sorted(({"ia": k[0], "modelo": k[1], **_soma(v)} for k, v in por.items()), key=lambda m: -m["pedidos"]),
            "ultimos": ls[-12:][::-1]}
