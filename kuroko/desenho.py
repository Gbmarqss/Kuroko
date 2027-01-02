"""Desenho de uma página: apaga os textos originais e escreve a tradução. É o mesmo código para o capítulo
inteiro (run.py) e para a página que está aberta no editor (atualizar), então a prévia é sempre o resultado final."""
import hashlib, json, os, re
from functools import partial
from pathlib import Path

from . import edicao, revisao, sfx_br
from .documento import abrir_rgb, gravar
from .fontmatch import resolve_fonts, text_style
from .lang import classic, is_ja, rtl
from .limpa import camada
from .llm import lint
from .qa import check_page
from .render import altura_da_letra, is_caps, over_art, typeset, typeset_caption, typeset_note


def _katakana_only(t):
    """SFX desenhado dentro de forma de balão (ex.: プルルル do telefone): só katakana/símbolos."""
    t = re.sub(r"[\s!?！？…・ー〜~.。、\-―]", "", t or "")
    return bool(t) and all("\u30a0" <= c <= "\u30ff" or "\uff66" <= c <= "\uff9f" for c in t)


def _medidas(info):
    """Resultado do desenho para o relatório; rect (onde o texto ficou) serve para a exportação não cortar por cima."""
    r = info.get("rect")
    return {**{k: v for k, v in info.items() if k != "rect"}, **({"rect": [int(v) for v in r]} if r else {})}


def split_sfx(it, translation):
    """SFX repetido e espalhado (várias palavras soltas, uma por segmento do OCR) com tradução de
    mesmo nº de palavras: devolve [(sub-item, palavra)] para diagramar cada uma no seu lugar."""
    if it["kind"] != "text_free":
        return None
    segs = [s for s in it.get("segments", []) if len(re.sub(r"[^A-Za-z]", "", s["text"])) >= 2]
    words = translation.split()
    if len(segs) < 2 or len(words) != len(segs) or any(len(s["text"].split()) != 1 for s in segs):
        return None
    segs = sorted(segs, key=lambda s: (round(s["box"][1] / 40), s["box"][0]))
    return [(dict(it, box=s["box"], segments=[s]), w) for s, w in zip(segs, words)]


def separar_sfx(pages, res):
    """Decide o que fazer com cada SFX. Dicionário PT-BR (mesma escolha em todos os capítulos, sem IA) conforme
    MANGA_SFX_MODO. Muda res no lugar; devolve (contagem, chaves dos itens que são SFX)."""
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
    return sfx_stats, sfx_keys


# ------------------------------------------------------------------ respostas da IA, antes das edições
def guardar_respostas(work: Path, res):
    gravar(work / "respostas.json", json.dumps([dict(r, page=k[0], id=k[1]) for k, r in sorted(res.items())], ensure_ascii=False, indent=1))


def ler_respostas(work: Path):
    """{(página, id): resposta} ou None em capítulo traduzido por uma versão que não guardava este arquivo."""
    try:
        return {(r["page"], r["id"]): r for r in json.loads((work / "respostas.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return None if (work / "traducao.json").exists() else {}


# ------------------------------------------------------------------ desenho
def _estilo(style, forma):
    """Cor e contorno escolhidos no editor por cima do estilo detectado."""
    s = dict(style); borda = forma.get("borda")
    if forma.get("cor"):
        s["fill"] = forma["cor"]
    if borda == "sem":
        s["sem_contorno"] = True
    elif borda:
        s.update(outlined=True, stroke=borda)
    return s


def desenhar(p, res, fonts, sfx_keys, original, origem: Path, work: Path, ed, camadas=None):
    """p = página de edicao.pagina; ed = revisao.ler(work). Devolve (imagem, linhas do relatório).
    camadas: dicionário que recebe a página limpa e cada texto escrito nela (ver psd.py)."""
    pg = p["page"]; arte = os.environ.get("MANGA_TEXTO_ARTE", "discreto"); placed, notes, plano, so_limpar, report = [], [], [], [], []
    formas = {it["id"]: ed["itens"].get(edicao.chave(pg, it["id"]), {}) for it in p["items"]}

    def dados(it, r):
        """(completa, curta, maiúsculas)"""
        f = formas[it["id"]]
        if f.get("caixa") == "normal" and f.get("translation"):       # a regra de maiúsculas não vale para este texto
            return f["translation"], f.get("short") or f["translation"], False
        return r["translation"], r["short"], True if f.get("caixa") == "alta" else is_caps(it["ocr"])

    def anotar(it, r, info, **mais):
        report.append({"page": pg, "id": it["id"], "src": r["ocr_fixed"], **_medidas(info), **mais, "confidence": r["confidence"],
                       "lint": r["lint"], "review": r["confidence"] < 0.6 or bool(r["lint"]) or not info["fit"]})

    for it in p["items"]:
        key = (pg, it["id"]); r = res.get(key); f = formas[it["id"]]; solta = it.get("novo") and not it.get("ocr")
        if not r:
            continue
        if r["action"] == "limpar":
            so_limpar.append((it, text_style(original, it))); continue
        if r["action"] != "translate" or not r["translation"].strip():
            continue
        fz = fonts[key]
        if f.get("modo") == "legenda":
            notes.append((it, r, "legenda")); continue
        if f.get("modo") != "texto" and not solta:
            if r.get("sfx_ja") == "legenda":   # SFX desenhado fica; legenda vai por último (nada a apaga)
                notes.append((it, r, "nota")); continue
            if (it["kind"] == "text_free" and key not in sfx_keys and arte == "discreto"
                    and over_art(original, it)):        # texto sobre a arte: legenda discreta, arte intacta
                notes.append((it, r, "legenda")); continue
        plano.append((it, r, fz))
    apagar = [(it, fz["style"]) for it, _, fz in plano if not (it.get("novo") and not it.get("ocr"))]   # caixa sem texto lido: nada a apagar
    img, lisos = camada(work, origem, original, apagar + so_limpar, edicao.tracos(ed, pg))
    if camadas is not None:
        camadas.update(limpa=img.copy(), textos=placed)
    for it, r, fz in plano:
        plain = lisos.get(it["id"]); f = formas[it["id"]]; estilo = _estilo(fz["style"], f); cheia, curta, caps = dados(it, r)
        viz = [o["box"] for o, _, _ in plano if o is not it and o["kind"] == "text_bubble"]
        forma = {k: f[k] for k in ("quadro", "desl", "giro", "tamanho") if f.get(k)}
        if plain is None and "quadro" not in forma and it["kind"] == "text_free":
            forma["quadro"] = it["box"]         # criada à mão num lugar sem texto: o texto ocupa a caixa
        if it.get("em_pe") and "quadro" not in f:      # frase deitada na lateral: a tradução sai no mesmo sentido
            x0, y0, x1, y1 = it["box"]; cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (y1 - y0) / 2, (x1 - x0) / 2
            forma.update(quadro=[round(cx - a), round(cy - b), round(cx + a), round(cy + b)]); forma.setdefault("giro", it["em_pe"])
        parts = split_sfx(it, cheia) if not set(forma) - {"desl"} else None
        if parts:      # "BONK BONK BONK" espalhado: cada palavra vai no lugar da sua
            infos = [typeset(img, sub, w, w, fz["font"], estilo, caps=caps, allow_vertical=False, forma=forma) for sub, w in parts]
            info = dict(infos[0], fit=all(i["fit"] for i in infos))
            rs = [i["rect"] for i in infos if i.get("rect")]
            if rs:
                info["rect"] = [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]
                info["moldura"] = info["rect"]; info["partes"] = [{k: i[k] for k in ("size", "linhas", "contorno")} for i in infos if i.get("rect")]
            placed += [(sub, i) for (sub, _), i in zip(parts, infos)]
        else:
            info = typeset(img, it, cheia, curta, fz["font"], estilo, caps=caps,
                           allow_vertical=not (is_ja() and it["kind"] == "text_bubble"), vizinhos=viz, forma=forma, letra=altura_da_letra(original, it))
            placed.append((it, info))
        anotar(it, r, info, estilo="texto", font_src=fz["font_src"], clean="cor lisa" if plain else "LaMa" if plain is not None else "nenhuma")
    # legendas de SFX/placas: depois de tudo, fugindo dos balões e textos já colocados
    tr = {i for (q, i), r in res.items() if q == pg and r["action"] == "translate"}
    avoid = [i["box"] for i in p["items"] if i["id"] in tr] + [i["bubble"] for i in p["items"] if i.get("bubble")]           + [inf["rect"] for _, inf in placed if inf.get("rect")]
    for it, r, tipo in notes:
        others = [a for a in avoid if a != it["box"]]; f = formas[it["id"]]; cheia, curta, caps = dados(it, r)
        forma = {k: f[k] for k in ("quadro", "giro", "tamanho") if f.get(k)}; fonte = f.get("font")
        if tipo == "nota" and (forma or f.get("cor") or f.get("borda")):        # mexida à mão: vira texto comum, sem apagar a arte
            forma.setdefault("quadro", [int(v) for v in it["box"]])
            info = typeset(img, it, curta or cheia, curta, fonte or "Anton-Regular.ttf",
                           _estilo({"fill": "black", "stroke": "white", "outlined": True}, f), forma=forma)
        elif tipo == "nota":
            info = typeset_note(img, it, curta or cheia, fonte or "Anton-Regular.ttf", avoid=others)
        else:
            txt = cheia if len(cheia) <= 170 else (curta or cheia)
            info = typeset_caption(img, it, txt, fonte or os.environ.get("MANGA_FONTE_LEGENDA", "ComicNeue-Bold.ttf"), avoid=others,
                                   caps=caps, forma=forma)
        if info.get("rect"):
            avoid.append(info["rect"])
        placed.append((it, info))
        anotar(it, r, info, estilo=tipo, font_src="legenda SFX" if tipo == "nota" else "legenda discreta", clean="nenhuma")
    for q in check_page(img, placed):
        report.append({"page": pg, "qa": q})
    return img, report


def _ler(arq, padrao):
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


# ------------------------------------------------------------------ página que não mudou não é desenhada de novo
VERSAO = 3      # aumente quando o letreiramento mudar: todas as páginas são redesenhadas na próxima vez


def assinatura(p, res, fonts, sfx_keys, origem: Path, ed):
    """Resumo de tudo que decide como a página fica."""
    pg = p["page"]; s = origem.stat(); ids = [it["id"] for it in p["items"]]
    forma = {i: {c: v for c, v in ed["itens"].get(edicao.chave(pg, i), {}).items() if c not in revisao.SEM_DESENHO + ("comentarios",)} for i in ids}
    d = [VERSAO, s.st_size, s.st_mtime_ns, p["items"], [res.get((pg, i)) for i in ids], [{c: v for c, v in (fonts.get((pg, i)) or {}).items() if c != "font_src"} for i in ids],
         [(pg, i) in sfx_keys for i in ids], forma, list(edicao.tracos(ed, pg)),
         sorted((k, v) for k, v in os.environ.items() if k in ("MANGA_SRC_LANG", "MANGA_DST_LANG", "MANGA_TEXTO_ARTE", "MANGA_FONTE_LEGENDA"))]
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def vale(work: Path, png: Path, sinal):
    d = _ler(work / "desenho.json", {}).get(png.stem)
    return bool(d) and png.exists() and d[:2] == [sinal, png.stat().st_mtime_ns]


def assinar(work: Path, png: Path, sinal, ed):
    """ed: a revisão que foi desenhada. O nº de mudanças dela diz depois se a página ficou para trás."""
    d = _ler(work / "desenho.json", {}); d[png.stem] = [sinal, png.stat().st_mtime_ns, ed["paginas"].get(png.stem, {}).get("mudou", 0)]; gravar(work / "desenho.json", json.dumps(d))


def atrasadas(cap: Path):
    """Páginas com edição que ainda não foi desenhada (ex.: o programa fechou antes). Só lê o que está anotado, sem abrir imagem."""
    work, out = cap / "work", cap / "output"; d = _ler(work / "desenho.json", {}); r = []
    for pg, p in revisao.ler(work)["paginas"].items():
        png = out / f"{pg}.png"
        if p.get("mudou") and png.exists():
            s = d.get(pg); em_dia = s and len(s) > 2 and s[1] == png.stat().st_mtime_ns and s[2] >= p["mudou"]
            r += [] if em_dia else [pg]
    return sorted(r)


def linhas_de(out: Path):
    """{página: linhas do relatório} do último desenho."""
    d = {}
    for r in _ler(out / "relatorio.json", {}).get("items", []):
        d.setdefault(r.get("page"), []).append(r)
    return d


def _refazer(cap: Path, pg: str, bible: dict, camadas=None):
    """(original, imagem, relatório, respostas, fontes) de uma página com as edições gravadas. Não chama a IA.
    None se o capítulo é de uma versão antiga e precisa passar uma vez pelo redesenho completo."""
    work = cap / "work"; origem = next(p for p in (cap / "input").glob(f"{pg}.*")); base = ler_respostas(work)
    if base is None:
        return None
    original = abrir_rgb(origem); ed = revisao.ler(work); p = edicao.pagina(work, pg, ed, rtl())
    ids = {it["id"] for it in p["items"]}; res = {k: r for k, r in base.items() if k[0] == pg and k[1] in ids}
    revisao.aplicar(res, [p], work, partial(lint, estilo=bible.get("estilo")), ed); _, sfx = separar_sfx([p], res)
    fonts, _ = resolve_fonts([p], {pg: original}, res, bible); revisao.fontes(fonts, work, ed)
    return (original, *desenhar(p, res, fonts, sfx, original, origem, work, ed, camadas), res, fonts, assinatura(p, res, fonts, sfx, origem, ed), ed)


def em_camadas(cap: Path, pg: str, bible: dict):
    """(original, limpa, pronta, [(item, onde e como o texto foi escrito)]) para exportar em camadas."""
    c = {}; r = _refazer(cap, pg, bible, c)
    if r is None:
        raise ValueError("este capítulo é de uma versão antiga: espere os arquivos ficarem “Em dia” nesta tela e repita")
    return r[0], c["limpa"], r[1], c["textos"]


def atualizar(cap: Path, pg: str, bible: dict):
    """Redesenha uma página e atualiza o relatório. False: capítulo de versão antiga (ver _refazer)."""
    r = _refazer(cap, pg, bible); work, out = cap / "work", cap / "output"
    if r is None:
        return False
    _, img, linhas, res, fonts, sinal, ed = r
    out.mkdir(parents=True, exist_ok=True); tmp = out / f"{pg}.tmp"
    img.save(tmp, "PNG", compress_level=1); os.replace(tmp, out / f"{pg}.png")
    rel = _ler(out / "relatorio.json", {"summary": "", "fonts": {}, "items": []})
    rel["items"] = sorted([r for r in rel["items"] if r.get("page") != pg] + linhas, key=lambda r: (r["page"], r.get("id", 9999)))
    trad = [t for t in _ler(work / "traducao.json", []) if t["page"] != pg]
    trad += [dict(r, page=k[0], id=k[1], font=fonts[k]["font"] if k in fonts else None) for k, r in res.items()]
    gravar(work / "traducao.json", json.dumps(sorted(trad, key=lambda t: (t["page"], t["id"])), ensure_ascii=False, indent=1))
    gravar(out / "relatorio.json", json.dumps(rel, ensure_ascii=False, indent=1)); assinar(work, out / f"{pg}.png", sinal, ed)
    return True
