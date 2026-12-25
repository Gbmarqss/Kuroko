"""Caixas de texto de uma página como o usuário as deixou: o que a detecção achou + o que foi criado, juntado,
dividido ou apagado no editor. work/NNN.json (detecção) nunca muda; tudo fica em revisao.json e pode ser desfeito.

As coordenadas são sempre as do arquivo da página [x0, y0, x1, y1].
"""
import json, re
from pathlib import Path

from . import revisao
from .geometria import inside, reading_order
from .revisao import PRIMEIRO_NOVO, chave

MIN_LADO = 6


def rotulo(id_):
    """Nome curto da caixa na tela: 3, ou +1 se foi criada à mão."""
    return str(id_) if id_ < PRIMEIRO_NOVO else f"+{id_ - PRIMEIRO_NOVO + 1}"


def _lida(work, page):
    try:
        return json.loads((Path(work) / f"{page}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"page": page, "items": []}


def pagina(work: Path, page, d=None, direita=True, dados=None):
    """Página com as caixas que valem agora. direita = lê da direita para a esquerda (só ordena as caixas novas)."""
    d = d or revisao.ler(work); p = dict(dados or _lida(work, page))
    fora = {k for k, it in d["itens"].items() if it.get("apagada")}
    itens = [it for it in p["items"] if chave(page, it["id"]) not in fora]
    novos = [(int(k.split("#")[1]), n) for k, n in d["novos"].items() if k.split("#")[0] == page and k not in fora]
    for id_, n in sorted(novos):
        it = {"id": id_, "bubble": None, "ocr": "", "ocr_conf": 1.0, "flags": [], "segments": [], "refined": True, **n, "novo": True}
        ordem = reading_order([*itens, it], 0, rtl=direita); k = ordem.index(it)
        itens.insert(itens.index(ordem[k - 1]) + 1 if k else 0, it)
    p["items"] = itens
    return p


def _achar(work, page, ids, d=None):
    its = {it["id"]: it for it in pagina(work, page, d)["items"]}
    faltam = [i for i in ids if i not in its]
    if faltam:
        raise ValueError(f"caixa {', '.join(rotulo(i) for i in faltam)} não existe nesta página")
    return [its[i] for i in ids]


def _novo_id(d, page):
    usados = [int(k.split("#")[1]) for k in [*d["novos"], *d["itens"]] if k.split("#")[0] == page]
    return max([PRIMEIRO_NOVO - 1, *usados]) + 1


def mexida(d, page, id_):
    """O texto foi tirado do lugar do original?"""
    ed = d["itens"].get(chave(page, id_), {})
    return bool(ed.get("quadro") or ed.get("desl"))


def arrumar_caixa(box, tamanho):
    """Caixa dentro da página, com os cantos em ordem. Erro se ficar pequena demais."""
    W, H = tamanho; x0, y0, x1, y1 = (int(round(float(v))) for v in box)
    x0, x1 = sorted((min(max(x0, 0), W), min(max(x1, 0), W))); y0, y1 = sorted((min(max(y0, 0), H), min(max(y1, 0), H)))
    if x1 - x0 < MIN_LADO or y1 - y0 < MIN_LADO:
        raise ValueError("caixa pequena demais")
    return [x0, y0, x1, y1]


def _uniao(caixas):
    return [min(b[0] for b in caixas), min(b[1] for b in caixas), max(b[2] for b in caixas), max(b[3] for b in caixas)]


def criar(work, page, box, tamanho, autor="você"):
    """Caixa nova. O texto original é lido depois, em ler_texto (precisa do OCR)."""
    box = arrumar_caixa(box, tamanho)

    def fn(d):
        dono = next((it["bubble"] for it in pagina(work, page, d)["items"] if it.get("bubble") and inside(box, it["bubble"], 0.7)), None)
        i = _novo_id(d, page)
        d["novos"][chave(page, i)] = {"box": box, "kind": "text_bubble" if dono else "text_free", "bubble": dono}
        return i
    return revisao.mudar(work, page, "nova caixa", fn, autor)


def gravar_leitura(work, page, id_, leitura):
    """Resultado do OCR de uma caixa criada à mão: entra no mesmo passo de desfazer da criação."""
    k = chave(page, id_)

    def fn(d):
        if k in d["novos"]:                     # pode ter sido desfeita enquanto o OCR lia
            d["novos"][k] = {**d["novos"][k], **leitura}
    ult = revisao.ultimo(work)
    revisao.mudar(work, page, "leitura do texto", fn, juntar=bool(ult) and any(m[0] == ["novos", k] for m in ult["mud"]))


def apagar(work, page, ids, autor="você"):
    _achar(work, page, ids)

    def fn(d):
        for i in ids:
            d["itens"].setdefault(chave(page, i), {})["apagada"] = True
    revisao.mudar(work, page, "apagar caixa" if len(ids) == 1 else "apagar caixas", fn, autor)


def _texto(d, trad, page, it):
    """(tradução, versão curta) em vigor de uma caixa."""
    ed = d["itens"].get(chave(page, it["id"]), {}); t = trad.get(it["id"], {})
    cheia = ed.get("translation", t.get("translation_ia", t.get("translation", "")) or "")
    return cheia, ed.get("short", cheia if "translation" in ed else t.get("short") or "")


def juntar(work, page, ids, trad, direita=True, autor="você"):
    """Várias caixas viram uma. trad = {id: resposta da IA} para juntar também as traduções."""
    if len(set(ids)) < 2:
        raise ValueError("escolha pelo menos duas caixas")
    its = _achar(work, page, list(dict.fromkeys(ids)))
    ordem = {it["id"]: k for k, it in enumerate(pagina(work, page, direita=direita)["items"])}
    its.sort(key=lambda it: ordem[it["id"]])
    if len({tuple(it["bubble"]) for it in its if it.get("bubble")}) == 1 and all(it.get("bubble") for it in its):
        its.sort(key=lambda it: (it["box"][1] + it["box"][3]) / 2)      # mesmo balão: de cima para baixo
    baloes = [it["bubble"] for it in its if it.get("bubble")]

    def fn(d):
        i = _novo_id(d, page)
        d["novos"][chave(page, i)] = {
            "box": _uniao([it["box"] for it in its]), "kind": "text_bubble" if baloes else "text_free",
            "bubble": _uniao(baloes) if baloes else None, "ocr": " ".join(_ocr(d, page, it) for it in its).strip(),
            "ocr_conf": min(it.get("ocr_conf") or 0 for it in its),
            "segments": [s for it in its for s in it.get("segments") or []], "origem": [it["id"] for it in its]}
        textos = [_texto(d, trad, page, it) for it in its]
        cheia, curta = (" ".join(t[k] for t in textos if t[k]).strip() for k in (0, 1))
        if cheia:
            d["itens"][chave(page, i)] = {"translation": cheia, "short": curta or cheia}
        for it in its:
            d["itens"].setdefault(chave(page, it["id"]), {})["apagada"] = True
        return i
    return revisao.mudar(work, page, "juntar caixas", fn, autor)


def _ocr(d, page, it):
    return d["itens"].get(chave(page, it["id"]), {}).get("ocr_fixed") or it.get("ocr") or ""


def _cortar_texto(texto, parte):
    """Divide o texto perto da fração `parte`, de preferência no fim de uma frase."""
    sep = "" if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", texto) else " "      # japonês e chinês não separam palavras
    pal = texto.split() if sep else list("".join(texto.split()))
    if len(pal) < 2:
        return texto, ""
    alvo = parte * len(sep.join(pal))

    def custo(k):
        dist = abs(len(sep.join(pal[:k])) - alvo) / max(1, len(texto))
        if not sep and pal[k] in "。、！？!?…」』）ーっゃゅょッャュョ":      # nunca começa a segunda metade
            return dist + 1
        return dist - (0.25 if re.search(r"[.!?…。！？」』]['\"”’)]*$", pal[k - 1]) else 0.08 if pal[k - 1][-1] in ",;:—-、" else 0)
    k = min(range(1, len(pal)), key=custo)
    return sep.join(pal[:k]), sep.join(pal[k:])


def _corte(it):
    """(eixo, posição) onde dividir: o maior vão entre as linhas lidas; sem elas, o meio do lado maior."""
    x0, y0, x1, y1 = it["box"]; segs = [s["box"] for s in it.get("segments") or []]; melhor = None
    for e in (1, 0):
        fim = None
        for a, b in sorted((s[e], s[e + 2]) for s in segs):
            if fim is not None and (melhor is None or a - fim > melhor[0]):
                melhor = (a - fim, e, (a + fim) // 2)
            fim = b if fim is None else max(fim, b)
    if melhor and it["box"][melhor[1]] + MIN_LADO <= melhor[2] <= it["box"][melhor[1] + 2] - MIN_LADO:
        return melhor[1:]
    return (1, (y0 + y1) // 2) if y1 - y0 >= x1 - x0 else (0, (x0 + x1) // 2)


def dividir(work, page, id_, trad, direita=True, autor="você"):
    """Uma caixa vira duas. Devolve os dois ids, na ordem de leitura."""
    it = _achar(work, page, [id_])[0]; eixo, pos = _corte(it); b = it["box"]
    if b[eixo + 2] - b[eixo] < 2 * MIN_LADO:
        raise ValueError("caixa pequena demais para dividir")
    a, c = list(b), list(b); a[eixo + 2] = c[eixo] = pos; partes = [a, c]
    if eixo == 0 and direita:
        partes.reverse()
    segs = [[s for s in it.get("segments") or [] if inside(s["box"], p, 0.5)] for p in partes]

    def fn(d):
        cheia, curta = _texto(d, trad, page, it); ocr = _ocr(d, page, it); ids = []
        lidos = [" ".join(s["text"] for s in g) for g in segs]
        frac = len(lidos[0]) / max(1, len(lidos[0]) + len(lidos[1])) if all(lidos) else 0.5
        ocrs, cheias, curtas = (_cortar_texto(t, frac) for t in (ocr, cheia, curta))
        for k, p in enumerate(partes):
            i = _novo_id(d, page); ids.append(i)
            d["novos"][chave(page, i)] = {"box": p, "kind": it["kind"], "bubble": it.get("bubble"), "ocr": ocrs[k],
                                          "ocr_conf": it.get("ocr_conf"), "segments": segs[k], "origem": [id_]}
            if cheias[k]:
                d["itens"][chave(page, i)] = {"translation": cheias[k], "short": curtas[k] or cheias[k]}
        d["itens"].setdefault(chave(page, id_), {})["apagada"] = True
        return ids
    return revisao.mudar(work, page, "dividir caixa", fn, autor)


# ------------------------------------------------------------------ pincel
MODOS_PINCEL = ("apagar", "cor", "restaurar")


def pincelar(work, page, traco, tamanho, autor="você"):
    W, H = tamanho; pts = traco.get("pts") or []
    if traco.get("modo") not in MODOS_PINCEL or not 1 <= len(pts) <= 5000:
        raise ValueError("traço inválido")
    t = {"modo": traco["modo"], "r": min(400, max(1, int(traco.get("r", 12)))),
         "pts": [[min(max(int(round(float(x))), -400), W + 400), min(max(int(round(float(y))), -400), H + 400)] for x, y in pts]}
    if t["modo"] == "cor":
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(traco.get("cor"))):
            raise ValueError("cor inválida")
        t["cor"] = traco["cor"].lower()

    def fn(d):
        tr = d["pincel"].setdefault(page, {}); tr[str(max([0, *map(int, tr)]) + 1)] = t
    revisao.mudar(work, page, "pincel", fn, autor)


def limpar_pincel(work, page, autor="você"):
    revisao.mudar(work, page, "limpar o pincel", lambda d: d["pincel"].pop(page, None) and None, autor)


def tracos(d, page):
    """Pinceladas da página, na ordem em que foram feitas."""
    return [t for _, t in sorted(d["pincel"].get(page, {}).items(), key=lambda x: int(x[0]))]
