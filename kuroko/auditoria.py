"""O que o Kuroko está gastando agora: processador, memória, disco, processos, fila e pedidos à IA.

Só é medido enquanto o painel de auditoria está aberto.
"""
import os, platform, sys, threading, time
from collections import deque
from pathlib import Path

from . import config, consumo, fila, registro

NASCEU = time.time()
TEMPOS = deque(maxlen=300)          # (caminho, ms) das últimas respostas da interface
_PROCS, _TAM = {}, {"v": None, "quando": 0, "fazendo": False}
_TRAVA = threading.Lock(); _ULTIMO = {"t": 0}
IAS = ("claude", "codex", "agy", "node", "ollama")


def _grupos(ps):
    """Processo -> de quem é: a própria interface, quem traduz, quem atende o editor, os programas de IA ou a janela."""
    eu = ps.Process(); raiz = {getattr(o.proc, "pid", None): n for o, n in ((fila.OPERARIO, "Tradução"), (fila.ESTUDIO, "Editor"))}
    out = {eu.pid: "Interface"}; filhos = [(p, None) for p in eu.children()]
    while filhos:
        p, dono = filhos.pop()
        try:
            dono = raiz.get(p.pid) or ("Programa da IA" if Path(p.name()).stem.lower() in IAS else None) or dono or "Janela e auxiliares"
            out[p.pid] = dono; filhos += [(f, dono) for f in p.children()]
        except ps.Error:
            continue
    return out


def _so_dele(m):
    """Memória só deste processo: o que é dividido entre vários contaria mais de uma vez na soma."""
    return getattr(m, "private", 0) or max(0, m.rss - getattr(m, "shared", 0))


def _medir(ps):
    grupos = _grupos(ps); n = os.cpu_count() or 1; soma = {}
    for pid in set(_PROCS) - set(grupos):
        del _PROCS[pid]
    for pid, g in grupos.items():
        try:
            p = _PROCS.get(pid)
            if p is None or not p.is_running():          # o número pode ter sido reusado por outro programa
                p = _PROCS[pid] = ps.Process(pid)
            with p.oneshot():
                s = soma.setdefault(g, {"nome": g, "cpu": 0.0, "mem": 0, "n": 0}); s["cpu"] += p.cpu_percent(None) / n; s["mem"] += _so_dele(p.memory_info()); s["n"] += 1
        except ps.Error:
            _PROCS.pop(pid, None)
    return ps.cpu_percent(None), sorted(({**s, "cpu": round(min(100, s["cpu"]), 1)} for s in soma.values()), key=lambda s: -s["mem"])


def _tamanho(p):
    t = 0
    for raiz, _, arqs in os.walk(p):
        for a in arqs:
            f = os.path.join(raiz, a)
            try:
                t += 0 if os.path.islink(f) else os.path.getsize(f)
            except OSError:
                pass
    return t


def _pastas():
    """Somar pastas grandes demora: é feito ao fundo e vale dez minutos."""
    if not _TAM["fazendo"] and time.time() - _TAM["quando"] > 600:
        _TAM["fazendo"] = True

        def somar():
            try:
                from huggingface_hub.constants import HF_HUB_CACHE
                _TAM["v"] = {"biblioteca": _tamanho(config.biblioteca()), "modelos": _tamanho(HF_HUB_CACHE)}
            finally:
                _TAM.update(quando=time.time(), fazendo=False)
        threading.Thread(target=somar, daemon=True).start()
    return _TAM["v"]


def _disco(ps):
    p = config.biblioteca()
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        d = ps.disk_usage(str(p)); return {"livre": d.free, "total": d.total}
    except OSError:
        return None


def retrato():
    import psutil as ps
    with _TRAVA:
        if time.time() - _ULTIMO["t"] > 10:              # a 1ª medida do processador precisa de um intervalo
            _medir(ps); time.sleep(.2)
        cpu, procs = _medir(ps); _ULTIMO["t"] = time.time()
    m = ps.virtual_memory(); js = list(fila.JOBS.values()); ts = list(TEMPOS); pior = max(ts, key=lambda x: x[1], default=None)
    return {"maquina": {"cpu": round(cpu), "nucleos": os.cpu_count(), "mem_usada": m.total - m.available, "mem_total": m.total, "disco": _disco(ps)},
            "processos": procs, "pastas": _pastas(), "ia": consumo.resumo(),
            "fila": {e: sum(j.estado == e for j in js) for e in ("rodando", "na fila", "pausado", "erro")},
            "respostas": {"n": len(ts), "media": round(sum(t for _, t in ts) / len(ts)) if ts else 0, "pior": {"rota": pior[0], "ms": round(pior[1])} if pior else None},
            "programa": {"versao": config.versao(), "aberto": round(time.time() - NASCEU), "python": platform.python_version(),
                         "sistema": "macOS" if sys.platform == "darwin" else f"{platform.system()} {platform.release()}"},
            "erros": registro.ultimos(20)}
