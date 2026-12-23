"""Benchmark: mesmo trecho do capítulo em cada modelo gratuito do OpenRouter."""
import json, sys, time, concurrent.futures as cf
from pathlib import Path
from PIL import Image
sys.path.insert(0, ".")
from kuroko import llm

# uso: python scripts/bench_openrouter.py MODELO1,MODELO2 PASTA_DO_CAPITULO 010,011,012
# (PASTA_DO_CAPITULO precisa ter input/ e work/ de uma execução anterior)
CH = Path(sys.argv[2]); PAGES = sys.argv[3].split(",")
pages = [json.loads((CH / "work" / f"{p}.json").read_text(encoding="utf-8")) for p in PAGES]
imgs = {p: Image.open(CH / "input" / f"{p}.png").convert("RGB") for p in PAGES}
bible = {"series": CH.name}
content = [{"type": "text", "text": llm.chapter_payload(pages, bible)}]
for p in pages:
    for it in p["items"]:
        if it["flags"]:
            content += [{"type": "text", "text": f'Recorte do texto original de [{p["page"]}#{it["id"]}] (OCR duvidoso):'},
                        llm._img_block(llm.text_crop(imgs[p["page"]], it), max_side=384)]
text_only = [content[0]]
want = {(p["page"], it["id"]) for p in pages for it in p["items"]}
VISION = {"nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free",
          "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "openrouter/free"}
models = sys.argv[1].split(",")

def run(m):
    t = time.time()
    try:
        out = llm._call_openrouter(content if m in VISION else text_only, models=[m], tries=int(__import__("os").environ.get("BENCH_TRIES","2")))
        got = {(str(r["page"]), r["id"]) for r in out.get("items", [])}
        res = {"model": m, "ok": True, "secs": round(time.time() - t, 1), "coverage": f"{len(got & want)}/{len(want)}", "out": out}
    except Exception as e:
        res = {"model": m, "ok": False, "secs": round(time.time() - t, 1), "error": str(e)[:300]}
    Path(f"scripts/bench_{m.replace('/', '_').replace(':', '_')}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res

print("itens:", len(want), "| recortes:", (len(content) - 1) // 2)
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(run, models):
        print(r["model"], r["ok"], r["secs"], "s", r.get("coverage", r.get("error", ""))[:200])
