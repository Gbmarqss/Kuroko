"""Métricas de cada tradução: tempo por etapa, tokens, GPU/CPU/RAM, contagens e quanto a IA corrigiu.

Uso no código:
    with medir("ocr"): ...          # soma o tempo da etapa
    mon = Monitor(); mon.start() ... mon.stop()   # amostra GPU (nvidia-smi) em segundo plano
"""
import csv, difflib, json, os, re, shutil, subprocess, sys, threading, time
from contextlib import contextmanager
from pathlib import Path

from .config import SEM_TERMINAL

ETAPAS = {}


@contextmanager
def medir(nome):
    t = time.time()
    try:
        yield
    finally:
        ETAPAS[nome] = ETAPAS.get(nome, 0.0) + time.time() - t


def device():
    """Só para quem ainda usa torch (manga-ocr, MANGA_DETECTOR=torch): 'cuda' se o torch enxergar uma
    NVIDIA e MANGA_DEVICE não mandar o contrário, senão 'cpu'. Os modelos ONNX usam device.py."""
    want = os.environ.get("MANGA_DEVICE", "auto")
    if want == "cpu" or want not in ("auto", "cuda"):
        return "cpu"
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _ram_pico_mb():
    """Pico de memória do processo em MB (0 se o sistema não informar)."""
    try:
        if os.name == "nt":                       # `resource` só existe em Linux e Mac
            import ctypes
            from ctypes import wintypes as w

            class PMC(ctypes.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD)] + [(n, ctypes.c_size_t) for n in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = w.HANDLE
            k.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
            m = PMC(); m.cb = ctypes.sizeof(m)
            ok = k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb)
            return round(m.PeakWorkingSetSize / 2**20, 0) if ok else 0
        import resource
        pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(pico / (2**20 if sys.platform == "darwin" else 1024), 0)      # Mac: bytes; Linux: KB
    except Exception:
        return 0


class Monitor:
    """Amostra uso de GPU e VRAM via nvidia-smi a cada `passo` s, mais o pico de memória do torch."""

    def __init__(self, passo=0.5):
        self.passo, self.amostras, self._fim = passo, [], threading.Event()
        self.smi = shutil.which("nvidia-smi")
        self.t0 = time.time(); self.cpu0 = os.times()

    def _loop(self):
        while not self._fim.wait(self.passo):
            try:
                out = subprocess.run([self.smi, "--query-gpu=utilization.gpu,memory.used,memory.total,power.draw",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5, **SEM_TERMINAL).stdout
                vals = [float(x) if x.strip() not in ("[N/A]", "N/A") else 0.0 for x in out.splitlines()[0].split(",")]
                self.amostras.append(vals)
            except Exception:
                pass

    def start(self):
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
        except Exception:
            pass
        if self.smi:
            threading.Thread(target=self._loop, daemon=True).start()
        return self

    def stop(self):
        self._fim.set()
        c = os.times()
        from . import device as dv
        r = {"device": dv.principal(), "onde_roda": dv.resumo(), "avisos_dispositivo": list(dv.AVISOS),
             "segundos": round(time.time() - self.t0, 1),
             "cpu_segundos": round((c.user - self.cpu0.user) + (c.system - self.cpu0.system), 1),
             "ram_pico_mb": _ram_pico_mb()}
        try:
            import torch
            if torch.cuda.is_available():
                r["gpu"] = torch.cuda.get_device_name(0)
                r["torch_vram_pico_mb"] = round(torch.cuda.max_memory_allocated() / 2**20, 0)
        except Exception:
            pass
        if self.amostras:
            u = [a[0] for a in self.amostras]; m = [a[1] for a in self.amostras]
            r.update({"gpu_uso_medio_pct": round(sum(u) / len(u), 1), "gpu_uso_pico_pct": max(u),
                      "vram_pico_mb": max(m), "vram_total_mb": self.amostras[0][2],
                      "gpu_potencia_media_w": round(sum(a[3] for a in self.amostras) / len(self.amostras), 1)})
        return r


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def ocr_correction(ocr, fixed):
    """(houve correção?, % de caracteres alterados) entre a leitura do OCR e a versão corrigida pela IA."""
    a, b = _norm(ocr), _norm(fixed)
    if a == b:
        return False, 0.0
    return True, round(100 * (1 - difflib.SequenceMatcher(None, a, b).ratio()), 1)


def chapter_metrics(pages, review_items, report, flagged, llm_stats, sistema, sfx_stats):
    itens = [it for p in pages for it in p["items"]]
    res = {(r["page"], r["id"]): r for r in review_items}
    bubbles = sum(p.get("n_bubbles", len({tuple(it["bubble"]) for it in p["items"] if it.get("bubble")})) for p in pages)
    kinds = {}
    for it in itens:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    corrigidos, dist, lidos_ia = 0, [], 0
    for p in pages:
        for it in p["items"]:
            r = res.get((p["page"], it["id"]))
            if not r:
                continue
            if not _norm(it["ocr"]):          # OCR não leu nada: a IA leu pelo recorte
                lidos_ia += 1 if _norm(r.get("ocr_fixed")) else 0
                continue
            ch, d = ocr_correction(it["ocr"], r.get("ocr_fixed"))
            if ch:
                corrigidos += 1; dist.append(d)
    trad = [x for x in report if "id" in x]
    confs = [it["ocr_conf"] for it in itens if it["ocr_conf"] > 0]
    respondidos = len(res)
    return {
        "paginas": len(pages),
        "baloes_detectados": bubbles,
        "textos": {"total": len(itens), "fala": kinds.get("text_bubble", 0), "texto_livre": kinds.get("text_free", 0),
                   "sfx_2a_passada": sum(1 for it in itens if it.get("sfx_pass")),
                   "sfx_nao_lidos": sum(len(p.get("sfx_suspeitos", [])) for p in pages)},
        "ocr": {"confianca_media": round(sum(confs) / len(confs), 3) if confs else 0,
                "leituras_suspeitas": sum(1 for it in itens if it.get("flags")),
                "sem_leitura": sum(1 for it in itens if not it["ocr"].strip())},
        "ia": {**llm_stats,
               "textos_respondidos": respondidos,
               "ocr_corrigido": corrigidos,
               "ocr_corrigido_pct": round(100 * corrigidos / respondidos, 1) if respondidos else 0,
               "ocr_mudanca_media_pct": round(sum(dist) / len(dist), 1) if dist else 0,
               "lidos_pela_ia": lidos_ia,
               "mantidos_sem_traduzir": sum(1 for r in res.values() if r.get("action") == "keep"),
               "pediu_imagem": sum(1 for r in res.values() if r.get("needs_image")),
               "reprovados_no_lint": sum(1 for r in res.values() if r.get("lint")),
               "escalados": len(flagged)},
        "sfx": sfx_stats,
        "resultado": {"traduzidos": len(trad), "couberam": sum(1 for x in trad if x.get("fit")),
                      "versao_curta": sum(1 for x in trad if x.get("used") and x.get("used") != res.get((x["page"], x["id"]), {}).get("translation")),
                      "para_revisar": sum(1 for x in trad if x.get("review"))},
        "tempo_etapas_s": {k: round(v, 1) for k, v in ETAPAS.items()},
        "sistema": sistema,
    }


def resumo_texto(m, titulo=""):
    t, ia, r, s, o = m["textos"], m["ia"], m["resultado"], m["sistema"], m["ocr"]
    gpu = (f'GPU {s.get("gpu", "")} · {s.get("onde_roda", "")} · uso médio {s.get("gpu_uso_medio_pct", "?")}% (pico {s.get("gpu_uso_pico_pct", "?")}%) · '
           f'VRAM pico {s.get("vram_pico_mb", s.get("torch_vram_pico_mb", "?"))} MB') if s["device"] == "cuda" and s.get("gpu_uso_medio_pct") is not None \
        else "roda em: " + s.get("onde_roda", "CPU")
    et = " · ".join(f"{k} {v}s" for k, v in m["tempo_etapas_s"].items())
    linhas = [
        f"┌─ Resumo {titulo}",
        f"│ Páginas {m['paginas']} · balões {m['baloes_detectados']} · textos {t['total']} "
        f"(fala {t['fala']}, livre/SFX {t['texto_livre']}; +{t['sfx_2a_passada']} SFX na 2ª passada, {t['sfx_nao_lidos']} não lidos)",
        f"│ OCR: confiança média {o['confianca_media']} · {o['leituras_suspeitas']} leituras suspeitas · {o['sem_leitura']} sem leitura",
        f"│ IA: {ia['calls']} pedidos agora ({ia['blocos_cache']} blocos do cache, {ia['blocos_pendentes']} pendentes) · "
        f"tokens agora {ia['in']:,} entrada / {ia['out']:,} saída · total com cache {ia['in_total']:,} / {ia['out_total']:,}"
        + (f" · custou US$ {ia['usd']:.4f}" if ia.get("usd") else ""),
        f"│     resolvidos sem IA {ia['de_graca']} · recortes de imagem {ia['recortes_imagem']} · escalados {ia['escalados']} · modelos {ia['models'] or '-'}"
        + (f" · {ia['falhas']} respostas inválidas ({ia['in_falhas']:,}/{ia['out_falhas']:,} tokens perdidos)" if ia.get("falhas") else ""),
        f"│ Correções da IA: OCR corrigido em {ia['ocr_corrigido']}/{ia['textos_respondidos']} textos "
        f"({ia['ocr_corrigido_pct']}%, mudança média {ia['ocr_mudanca_media_pct']}% dos caracteres) · "
        f"{ia['lidos_pela_ia']} que o OCR não leu · "
        f"mantidos {ia['mantidos_sem_traduzir']} · reprovados no lint {ia['reprovados_no_lint']}",
        f"│ SFX: {m['sfx'].get('dicionario', 0)} pelo dicionário PT-BR · {m['sfx'].get('mantidos', 0)} mantidos · "
        f"{m['sfx'].get('ia', 0)} adaptados pela IA",
        f"│ Resultado: {r['traduzidos']} traduzidos · {r['couberam']} couberam · {r['versao_curta']} com versão curta · "
        f"{r['para_revisar']} para revisar",
        f"│ Máquina: {s['segundos']}s ({et}) · CPU {s['cpu_segundos']}s · RAM pico {s['ram_pico_mb']:.0f} MB · {gpu}",
        *[f"│ ⚠ {a}" for a in s.get("avisos_dispositivo", [])],
        "└─",
    ]
    return "\n".join(linhas)


CAMPOS_CSV = ["data", "obra", "capitulo", "paginas", "baloes", "textos", "sfx_2a_passada", "pedidos_ia", "tokens_in",
              "tokens_out", "tokens_in_total", "tokens_out_total", "ocr_corrigido_pct", "escalados", "traduzidos",
              "para_revisar", "segundos", "device", "gpu_uso_medio_pct", "vram_pico_mb", "ram_pico_mb"]


def salvar(m, out_dir: Path, historico: Path, obra="", capitulo=""):
    (out_dir / "metricas.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    s, ia = m["sistema"], m["ia"]
    row = {"data": time.strftime("%Y-%m-%d %H:%M"), "obra": obra, "capitulo": capitulo, "paginas": m["paginas"],
           "baloes": m["baloes_detectados"], "textos": m["textos"]["total"], "sfx_2a_passada": m["textos"]["sfx_2a_passada"],
           "pedidos_ia": ia["calls"], "tokens_in": ia["in"], "tokens_out": ia["out"], "tokens_in_total": ia["in_total"],
           "tokens_out_total": ia["out_total"], "ocr_corrigido_pct": ia["ocr_corrigido_pct"], "escalados": ia["escalados"],
           "traduzidos": m["resultado"]["traduzidos"], "para_revisar": m["resultado"]["para_revisar"],
           "segundos": s["segundos"], "device": s["device"], "gpu_uso_medio_pct": s.get("gpu_uso_medio_pct", ""),
           "vram_pico_mb": s.get("vram_pico_mb", s.get("torch_vram_pico_mb", "")), "ram_pico_mb": s["ram_pico_mb"]}
    novo = not historico.exists()
    historico.parent.mkdir(parents=True, exist_ok=True)
    with historico.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
        if novo:
            w.writeheader()
        w.writerow(row)
