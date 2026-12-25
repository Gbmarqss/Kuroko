"""Tradução de um capítulo já baixado: python -m kuroko.run <pasta_paginas> <work> <saida> [--provider ...]"""
import argparse, json, re
from pathlib import Path
from .documento import Documento, Paginas, EXT, gravar
from .limpa import camada
from .tira import do_capitulo
from .biblia import guardar_resumo, para_ia
from .extract import process_page, refine_page
from .llm import review_translate, escalate_with_crops, lint, STATS, reset_stats
from . import metrics, sfx_br
from .fontmatch import resolve_fonts
from .render import typeset, typeset_note, typeset_caption, over_art, is_caps
from .lang import is_ja, classic, SRC_LANGS, DST_LANGS
import os
from .qa import check_page
from . import revisao


def _katakana_only(t):
    """SFX desenhado dentro de forma de balão (ex.: プルルル do telefone): só katakana/símbolos."""
    import re
    t = re.sub(r"[\s!?！？…・ー〜~.。、\-―]", "", t or "")
    return bool(t) and all("\u30a0" <= c <= "\u30ff" or "\uff66" <= c <= "\uff9f" for c in t)


def _medidas(info):
    """Resultado do desenho para o relatório; rect (onde o texto ficou) serve para a exportação não cortar por cima."""
    r = info.get("rect")
    return {**{k: v for k, v in info.items() if k != "rect"}, **({"rect": [int(v) for v in r]} if r else {})}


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


def translate_chapter(src: Path, work: Path, out: Path, provider: str, bible: dict, skip_extract=False, only=None, cap=None):
    """Traduz as páginas de src. Atualiza o dicionário bible (fontes, glossário, resumos) no lugar.
    Grava out/metricas.json e devolve (páginas, review, métricas).
    only = conjunto de páginas a redesenhar (as outras ficam como estão; usado pelo editor).
    cap = nº do capítulo na bíblia (padrão: tirado do nome da pasta)."""
    work.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    reset_stats(); metrics.ETAPAS.clear(); mon = metrics.Monitor().start()
    cap = cap or re.sub(r"^cap(?=\d)", "", src.resolve().parent.name)      # cap001 -> 001, como no batch
    paths = sorted(p for p in src.iterdir() if p.suffix.lower() in EXT)
    if only:                              # página que ainda não tem resultado entra junto
        only = set(only) | {p.stem for p in paths if not (out / f"{p.stem}.png").exists()}
    imgs = Paginas(paths)                 # abre só as páginas que precisar
    Documento.montar(src, do_capitulo(work, bible)).salvar(work / "documento.json")
    pages = []
    with metrics.medir("deteccao_ocr"):
        for p in paths:
            j = work / f"{p.stem}.json"
            if skip_extract and j.exists():
                d = json.loads(j.read_text(encoding="utf-8"))
                pages.append(d if only and p.stem not in only else refine_page(d, imgs[p.stem], work))
            else:
                pages.append(process_page(p, work))

    # 6-7: IA (texto, em blocos) + escalonamento com recorte só para os duvidosos
    _ia = metrics.medir("ia"); _ia.__enter__()
    ctx = para_ia(bible, cap)
    review = review_translate(pages, ctx, work, provider, imgs)
    res = {(r["page"], r["id"]): r for r in review["items"]}
    flagged = [r for r in review["items"] if r["action"] == "translate" and (r["needs_image"] or r["confidence"] < 0.6)]
    for r in escalate_with_crops(flagged, imgs, pages, ctx, work, provider)["items"]:
        if (r["page"], r["id"]) in res:
            r["lint"] = lint(r)
            res[(r["page"], r["id"])] = r
    for r in res.values():
        r.setdefault("lint", lint(r))
    n_hum = revisao.aplicar(res, pages, work, lint)      # edições feitas no editor valem mais que a IA
    if n_hum:
        print(f"[revisão] {n_hum} textos editados à mão aplicados")
    _ia.__exit__(None, None, None)

    # SFX: dicionário PT-BR (mesma escolha em todos os capítulos, sem IA) conforme MANGA_SFX_MODO
    sfx_stats = {"dicionario": 0, "mantidos": 0, "ia": 0}
    sfx_keys = set()          # itens que são SFX (não viram legenda discreta)
    for p in pages:
        for it in p["items"]:
            r = res.get((p["page"], it["id"]))
            if is_ja():   # dicionário de SFX é de inglês; em japonês vale o is_sfx da IA
                if r and r.get("action") == "translate" and r.get("is_sfx") and (it["kind"] != "text_bubble"
                                                                         or _katakana_only(r.get("ocr_fixed") or it["ocr"])):
                    m = os.environ.get("MANGA_SFX_JA", "legenda")
                    if m == "manter":
                        r["action"] = "keep"; sfx_stats["mantidos"] += 1
                    else:
                        r["sfx_ja"] = m; sfx_stats["ia"] += 1
                    sfx_keys.add((p["page"], it["id"]))
                continue
            k = sfx_br.apply(it, r) if r and classic() and not r.get("humano") else None   # dicionário é EN -> PT-BR
            if k or (r and r.get("is_sfx")) or it.get("sfx_pass"):
                sfx_keys.add((p["page"], it["id"]))
            if k:
                sfx_stats[{"dicionario": "dicionario", "mantido": "mantidos", "ia": "ia"}[k]] += 1

    # fonte e estilo por visão computacional (sem IA), com voto por capítulo + bíblia
    with metrics.medir("fontes"):
        fonts, learned = resolve_fonts([p for p in pages if not only or p["page"] in only], imgs, res, bible)
        revisao.fontes(fonts, work)
    _rd = metrics.medir("limpeza_diagramacao"); _rd.__enter__()

    report, outputs = [], []
    origem = {p.stem: p.name for p in paths}
    arte = os.environ.get("MANGA_TEXTO_ARTE", "discreto")
    old_rep = []
    if only and (out / "relatorio.json").exists():
        old_rep = [r for r in json.loads((out / "relatorio.json").read_text(encoding="utf-8")).get("items", []) if r.get("page") not in only]
    for p in pages:
        if only and p["page"] not in only:
            outputs.append(out / f'{p["page"]}.png'); continue
        original = imgs[p["page"]]; placed, notes, plano = [], [], []
        for it in p["items"]:
            key = (p["page"], it["id"]); r = res.get(key)
            if not r or r["action"] != "translate" or not r["translation"].strip():
                continue
            fz = fonts[key]
            if r.get("sfx_ja") == "legenda":   # SFX desenhado fica; legenda vai por último (nada a apaga)
                notes.append((it, r, "nota")); continue
            if (it["kind"] == "text_free" and key not in sfx_keys and arte == "discreto"
                    and over_art(original, it)):        # texto sobre a arte: legenda discreta, arte intacta
                notes.append((it, r, "legenda")); continue
            plano.append((it, r, fz))
        img, lisos = camada(work, src / origem[p["page"]], original, [(it, fz["style"]) for it, _, fz in plano])
        for it, r, fz in plano:
            plain = lisos[it["id"]]
            viz = [o["box"] for o, _, _ in plano if o is not it and o["kind"] == "text_bubble"]
            parts = split_sfx(it, r["translation"])
            if parts:      # "BONK BONK BONK" espalhado: cada palavra vai no lugar da sua
                infos = [typeset(img, sub, w, w, fz["font"], fz["style"], caps=is_caps(it["ocr"]), allow_vertical=False)
                         for sub, w in parts]
                info = dict(infos[0], fit=all(i["fit"] for i in infos))
                rs = [i["rect"] for i in infos if i.get("rect")]
                if rs:
                    info["rect"] = [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]
                placed += [(sub, i) for (sub, _), i in zip(parts, infos)]
            else:
                info = typeset(img, it, r["translation"], r["short"], fz["font"], fz["style"], caps=is_caps(it["ocr"]),
                               allow_vertical=not (is_ja() and it["kind"] == "text_bubble"), vizinhos=viz)
                placed.append((it, info))
            report.append({"page": p["page"], "id": it["id"], "src": r["ocr_fixed"], **_medidas(info),
                           "font_src": fz["font_src"], "clean": "cor lisa" if plain else "LaMa",
                           "confidence": r["confidence"], "lint": r["lint"], "review": r["confidence"] < 0.6 or bool(r["lint"]) or not info["fit"]})
        # legendas de SFX/placas: depois de tudo, fugindo dos balões e textos já colocados
        tr = {i for (pg, i), r in res.items() if pg == p["page"] and r["action"] == "translate"}
        avoid = [i["box"] for i in p["items"] if i["id"] in tr] + [i["bubble"] for i in p["items"] if i.get("bubble")] \
              + [inf["rect"] for _, inf in placed if inf.get("rect")]
        for it, r, tipo in notes:
            others = [a for a in avoid if a != it["box"]]
            if tipo == "nota":
                info = typeset_note(img, it, r["short"] or r["translation"], avoid=others)
            else:
                txt = r["translation"] if len(r["translation"]) <= 170 else (r["short"] or r["translation"])
                info = typeset_caption(img, it, txt, os.environ.get("MANGA_FONTE_LEGENDA", "ComicNeue-Bold.ttf"), avoid=others,
                                       caps=is_caps(it["ocr"]))
            if info.get("rect"):
                avoid.append(info["rect"])
            placed.append((it, info))
            report.append({"page": p["page"], "id": it["id"], "src": r["ocr_fixed"], **_medidas(info),
                           "font_src": "legenda SFX" if tipo == "nota" else "legenda discreta", "clean": "nenhuma", "confidence": r["confidence"], "lint": r["lint"],
                           "review": r["confidence"] < 0.6 or bool(r["lint"]) or not info["fit"]})
        qa = check_page(img, placed)
        for q in qa:
            report.append({"page": p["page"], "qa": q})
        img.save(out / f'{p["page"]}.png', compress_level=3); outputs.append(out / f'{p["page"]}.png')

    _rd.__exit__(None, None, None)
    report = sorted(old_rep + report, key=lambda r: (r["page"], r.get("id", 9999)))
    outputs.sort()
    velhas = {}
    if only and (work / "traducao.json").exists():      # páginas que não foram redesenhadas mantêm a fonte
        velhas = {(t["page"], t["id"]): t.get("font") for t in json.loads((work / "traducao.json").read_text(encoding="utf-8"))}
    gravar(work / "traducao.json", json.dumps(
        [dict(r, page=k[0], id=k[1], font=fonts[k]["font"] if k in fonts else velhas.get(k)) for k, r in sorted(res.items())],
        ensure_ascii=False, indent=1))
    learned = {**bible.get("fonts", {}), **learned}; bible["fonts"] = learned
    known = {g["term"].lower() for g in bible.get("glossary", [])}
    bible.setdefault("glossary", []).extend(g for g in review.get("glossary", []) if g["term"].lower() not in known)
    guardar_resumo(bible, cap, review["chapter_summary"])
    gravar(out / "relatorio.json", json.dumps({"summary": review["chapter_summary"], "fonts": learned,
                                                    "llm": {k: v for k, v in STATS.items() if k != "last"},
                                                    "escalated": len(flagged), "items": report},
                                                   ensure_ascii=False, indent=1))
    m = metrics.chapter_metrics(pages, list(res.values()), report, flagged,
                                {k: v for k, v in STATS.items() if k != "last"}, mon.stop(), sfx_stats)
    n_tr = sum(1 for r in report if "id" in r)
    n_rev = sum(1 for r in report if r.get("review") or "qa" in r)
    print(f"[ok] {len(outputs)} páginas, {n_tr} textos traduzidos, {n_rev} marcados para revisão, escalados: {len(flagged)}")
    return outputs, review, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("work"); ap.add_argument("out")
    ap.add_argument("--provider", default="anthropic"); ap.add_argument("--skip-extract", action="store_true")
    ap.add_argument("--bible", default=None)
    ap.add_argument("--paginas", default=None, help="só redesenha estas páginas (ex.: 001,004)")
    ap.add_argument("--lang", default=None, choices=SRC_LANGS, help="idioma de origem (padrão: en)")
    ap.add_argument("--to", default=None, choices=DST_LANGS, help="idioma de destino (padrão: pt-br)")
    ap.add_argument("--leitura", default=None, choices=["rtl", "ltr"], help="ordem de leitura (padrão: rtl p/ ja/en, ltr p/ os outros)")
    a = ap.parse_args()
    from . import config
    config.terminal_utf8(); config.aplicar_env()
    if a.lang:
        os.environ["MANGA_SRC_LANG"] = a.lang
    if a.to:
        os.environ["MANGA_DST_LANG"] = a.to
    if a.leitura:
        os.environ["MANGA_LEITURA"] = a.leitura
    bp = Path(a.bible) if a.bible else Path(a.work) / "biblia.json"
    bible = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
    _, _, m = translate_chapter(Path(a.src), Path(a.work), Path(a.out), a.provider, bible, a.skip_extract,
                                set(a.paginas.split(",")) if a.paginas else None)
    print(metrics.resumo_texto(m))
    metrics.salvar(m, Path(a.out), Path(a.out) / "metricas.csv")
    gravar(bp, json.dumps(bible, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
