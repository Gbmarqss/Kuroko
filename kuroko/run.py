"""Tradução de um capítulo já baixado: python -m kuroko.run <pasta_paginas> <work> <saida> [--provider ...]"""
import argparse, json
from pathlib import Path
from PIL import Image
from .extract import process_page, refine_page
from .llm import review_translate, escalate_with_crops, lint, STATS
from .fontmatch import resolve_fonts
from .render import clean, typeset, is_caps
from .qa import check_page


def split_sfx(it, translation):
    """SFX repetido e espalhado (várias palavras soltas, uma por segmento do OCR) com tradução de
    mesmo nº de palavras: devolve [(sub-item, palavra)] para diagramar cada uma no seu lugar."""
    import re
    if it["kind"] != "text_free":
        return None
    segs = [s for s in it.get("segments", []) if len(re.sub(r"[^A-Za-z]", "", s["text"])) >= 2]
    words = translation.split()
    if len(segs) < 2 or len(words) != len(segs) or any(len(s["text"].split()) != 1 for s in segs):
        return None
    segs = sorted(segs, key=lambda s: (round(s["box"][1] / 40), s["box"][0]))
    return [(dict(it, box=s["box"], segments=[s]), w) for s, w in zip(segs, words)]


def translate_chapter(src: Path, work: Path, out: Path, provider: str, bible: dict, skip_extract=False):
    """Traduz as páginas de src. Atualiza o dicionário bible (fontes, glossário, resumos) no lugar."""
    work.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    paths = sorted(src.glob("*.png"))
    pages = []
    for p in paths:
        j = work / f"{p.stem}.json"
        if skip_extract and j.exists():
            pages.append(refine_page(json.loads(j.read_text()), Image.open(p).convert("RGB"), work))
        else:
            pages.append(process_page(p, work))
    imgs = {p.stem: Image.open(p).convert("RGB") for p in paths}

    # 6-7: IA (texto, em blocos) + escalonamento com recorte só para os duvidosos
    review = review_translate(pages, bible, work, provider, imgs)
    res = {(r["page"], r["id"]): r for r in review["items"]}
    flagged = [r for r in review["items"] if r["action"] == "translate" and (r["needs_image"] or r["confidence"] < 0.6)]
    for r in escalate_with_crops(flagged, imgs, pages, bible, work, provider)["items"]:
        if (r["page"], r["id"]) in res:
            r["lint"] = lint(r)
            res[(r["page"], r["id"])] = r
    for r in res.values():
        r.setdefault("lint", lint(r))

    # fonte e estilo por visão computacional (sem IA), com voto por capítulo + bíblia
    fonts, learned = resolve_fonts(pages, imgs, res, bible)

    report, outputs = [], []
    for p in pages:
        img = imgs[p["page"]]; placed = []
        for it in p["items"]:
            key = (p["page"], it["id"]); r = res.get(key)
            if not r or r["action"] != "translate" or not r["translation"].strip():
                continue
            fz = fonts[key]
            img, plain = clean(img, it, fz["style"])
            parts = split_sfx(it, r["translation"])
            if parts:      # "BONK BONK BONK" espalhado: cada palavra vai no lugar da sua
                infos = [typeset(img, sub, w, w, fz["font"], fz["style"], caps=is_caps(it["ocr"]), allow_vertical=False)
                         for sub, w in parts]
                info = dict(infos[0], fit=all(i["fit"] for i in infos))
                placed += [(sub, i) for (sub, _), i in zip(parts, infos)]
            else:
                info = typeset(img, it, r["translation"], r["short"], fz["font"], fz["style"], caps=is_caps(it["ocr"]))
                placed.append((it, info))
            report.append({"page": p["page"], "id": it["id"], "src": r["ocr_fixed"], **{k: v for k, v in info.items() if k != "rect"},
                           "font_src": fz["font_src"], "clean": "cor lisa" if plain else "LaMa",
                           "confidence": r["confidence"], "lint": r["lint"], "review": r["confidence"] < 0.6 or bool(r["lint"]) or not info["fit"]})
        qa = check_page(img, placed)
        for q in qa:
            report.append({"page": p["page"], "qa": q})
        img.save(out / f'{p["page"]}.png'); outputs.append(out / f'{p["page"]}.png')

    bible["fonts"] = learned
    known = {g["term"].lower() for g in bible.get("glossary", [])}
    bible.setdefault("glossary", []).extend(g for g in review.get("glossary", []) if g["term"].lower() not in known)
    bible.setdefault("summaries", []).append(review["chapter_summary"])
    (out / "relatorio.json").write_text(json.dumps({"summary": review["chapter_summary"], "fonts": learned,
                                                    "llm": STATS, "escalated": len(flagged), "items": report},
                                                   ensure_ascii=False, indent=1))
    n_tr = sum(1 for r in report if "id" in r)
    n_rev = sum(1 for r in report if r.get("review") or "qa" in r)
    print(f"[ok] {len(outputs)} páginas, {n_tr} textos traduzidos, {n_rev} marcados para revisão, escalados: {len(flagged)}")
    return outputs, review


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("work"); ap.add_argument("out")
    ap.add_argument("--provider", default="anthropic"); ap.add_argument("--skip-extract", action="store_true")
    ap.add_argument("--bible", default=None)
    a = ap.parse_args()
    bp = Path(a.bible) if a.bible else Path(a.work) / "biblia.json"
    bible = json.loads(bp.read_text()) if bp.exists() else {}
    translate_chapter(Path(a.src), Path(a.work), Path(a.out), a.provider, bible, a.skip_extract)
    bp.write_text(json.dumps(bible, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
