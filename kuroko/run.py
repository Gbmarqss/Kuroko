"""Tradução de um capítulo já baixado: python -m kuroko.run <pasta_paginas> <work> <saida> [--provider ...]"""
import argparse, json, re
from pathlib import Path
from .documento import Documento, Paginas, EXT, gravar
from .tira import do_capitulo
from functools import partial
from .biblia import guardar_resumo, para_ia
from .extract import process_page, refine_page
from .llm import review_translate, escalate_with_crops, traduzir_avulsos, lint as _lint, STATS, reset_stats
from . import metrics, desenho, economia, edicao, llm, memoria
from .andamento import passo
from .desenho import guardar_respostas
from .fontmatch import resolve_fonts
from .lang import rtl, SRC_LANGS, DST_LANGS
import os
from . import revisao


def translate_chapter(src: Path, work: Path, out: Path, provider: str, bible: dict, skip_extract=False, only=None, cap=None, ia="tudo"):
    """Traduz as páginas de src. Atualiza o dicionário bible (fontes, glossário, resumos) no lugar.
    Grava out/metricas.json e devolve (páginas, review, métricas).
    only = conjunto de páginas a redesenhar (as outras ficam como estão; usado pelo editor).
    cap = nº do capítulo na bíblia (padrão: tirado do nome da pasta).
    ia = "tudo" pede o que ainda não tem resposta; "caixas", só as caixas mandadas traduzir no editor; "nada" não chama a IA
    nem lê página nova: aplica as edições ao que já existe."""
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
        for n, p in enumerate(paths):
            passo("ler", n, len(paths))
            j = work / f"{p.stem}.json"
            if skip_extract and j.exists():
                d = json.loads(j.read_text(encoding="utf-8"))
                pages.append(d if ia != "tudo" or (only and p.stem not in only) else refine_page(d, imgs[p.stem], work))
            elif ia != "tudo":
                pages.append({"page": p.stem, "items": []})      # continua sem ler: o editor segue oferecendo traduzir
            else:
                pages.append(process_page(p, work))
                print(f"[ler] página {p.stem} ({n + 1} de {len(paths)}): {len(pages[-1]['items'])} textos", flush=True)

    # 6-7: IA (texto, em blocos) + escalonamento com recorte só para os duvidosos
    _ia = metrics.medir("ia"); _ia.__enter__()
    ctx = dict(para_ia(bible, cap), correcoes=memoria.correcoes(work)); lint = partial(_lint, estilo=bible.get("estilo"))
    ed = revisao.ler(work)
    review = review_translate(pages, ctx, work, provider, imgs, ia == "tudo", revisao.prontos(ed))
    if llm.FALHAS and provider != "manual":      # o capítulo não pode parecer pronto com as páginas no original
        motivo = " ".join(llm.FALHAS[-1].split())[:400]
        if not only and not revisao.prontos(ed) and not any(r["action"] == "translate" and not r.get("local") for r in review["items"]):
            raise SystemExit(f"A IA não respondeu e nenhum texto foi traduzido. Motivo: {motivo}")
        print(f"[falta] A IA não respondeu {len(llm.FALHAS)} parte(s) do capítulo; esses textos ficaram no original. Motivo: {motivo}", flush=True)
    res = {(r["page"], r["id"]): r for r in review["items"]}
    flagged = [r for r in review["items"] if r["action"] == "translate" and (r["needs_image"] or r["confidence"] < 0.6)]
    faltou = [] if llm.FALHAS else economia.esquecidos(pages, review["items"], [g["term"] for g in review["glossary"]], revisao.prontos(ed))
    flagged = faltou + flagged; pedidos = {(r["page"], r["id"]) for r in faltou}
    for r in escalate_with_crops(flagged, imgs, pages, ctx, work, provider, ia == "tudo")["items"]:
        if (r["page"], r["id"]) in res or (r["page"], r["id"]) in pedidos:
            r["lint"] = lint(r)
            res[(r["page"], r["id"])] = r
    for r in res.values():
        r.setdefault("lint", lint(r))
    pages = [edicao.pagina(work, p["page"], ed, rtl(), p) for p in pages]
    for r in traduzir_avulsos([p for p in pages if not only or p["page"] in only], ed, ctx, work, provider, res, ia != "nada"):
        r["lint"] = lint(r); res[(r["page"], r["id"])] = r
    guardar_respostas(work, res)
    valem = {(p["page"], it["id"]) for p in pages for it in p["items"]}      # caixas apagadas no editor saem
    res = {k: r for k, r in res.items() if k in valem}
    if not review["chapter_summary"] and (out / "relatorio.json").exists():      # páginas trocadas de lugar: o resumo não muda
        review["chapter_summary"] = json.loads((out / "relatorio.json").read_text(encoding="utf-8")).get("summary", "")
    n_hum = revisao.aplicar(res, pages, work, lint, ed)      # edições feitas no editor valem mais que a IA
    if n_hum:
        print(f"[revisão] {n_hum} textos editados à mão aplicados")
    _ia.__exit__(None, None, None)

    sfx_stats, sfx_keys = desenho.separar_sfx(pages, res)

    # fonte e estilo por visão computacional (sem IA), com voto por capítulo + bíblia
    with metrics.medir("fontes"):
        fonts, learned = resolve_fonts([p for p in pages if not only or p["page"] in only], imgs, res, bible)
        revisao.fontes(fonts, work, ed)
    _rd = metrics.medir("limpeza_diagramacao"); _rd.__enter__()

    report, outputs = [], []
    origem = {p.stem: p.name for p in paths}
    old_rep = []
    if only and (out / "relatorio.json").exists():
        old_rep = [r for r in json.loads((out / "relatorio.json").read_text(encoding="utf-8")).get("items", []) if r.get("page") not in only]
    desenhar = [p["page"] for p in pages if not only or p["page"] in only]; passo("letrear", 0, len(desenhar)); iguais = 0
    antigas = desenho.linhas_de(out)
    for p in pages:
        if only and p["page"] not in only:
            outputs.append(out / f'{p["page"]}.png'); continue
        png, orig = out / f'{p["page"]}.png', src / origem[p["page"]]; sinal = desenho.assinatura(p, res, fonts, sfx_keys, orig, ed)
        outputs.append(png)
        if not only and desenho.vale(work, png, sinal):           # nada mudou nesta página desde o último desenho
            report += antigas.get(p["page"], []); iguais += 1
        else:
            img, linhas = desenho.desenhar(p, res, fonts, sfx_keys, imgs[p["page"]], orig, work, ed)
            report += linhas; img.save(png, compress_level=3); desenho.assinar(work, png, sinal, ed)
        passo("letrear", desenhar.index(p["page"]) + 1, len(desenhar))

    _rd.__exit__(None, None, None)
    if iguais:
        print(f"[ok] {iguais} página(s) sem mudança aproveitadas")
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
