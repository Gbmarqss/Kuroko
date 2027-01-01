"""Edições humanas de um capítulo (o que o editor da interface grava): work/revisao.json

{
 "itens": {"001#3": {"translation": "...", "short": "...", "action": "translate"|"keep"|"limpar",
                     "ocr_fixed": "...", "estado": "rascunho"|"traduzido"|"revisado"|"aprovado",
                     "font": "Bangers-Regular.ttf", "quadro": [x0, y0, x1, y1], "desl": [dx, dy], "giro": 12, "tamanho": 28,
                     "cor": "#rrggbb", "borda": "#rrggbb"|"sem", "modo": "texto"|"legenda", "caixa": "alta"|"normal",
                     "apagada": true, "ia": "texto original que o usuário mandou a IA traduzir",
                     "visto": ["códigos de duvidas.py aceitos ao conferir"], "nota": "...", "comentarios": [{"autor": "...", "texto": "...", "quando": "..."}]}},
 "novos": {"001#1001": {"box": [...], "kind": "...", "bubble": [...], "ocr": "...", "segments": [...], "origem": [2, 3]}},
 "pincel": {"001": {"1": {"modo": "apagar"|"cor"|"restaurar", "r": 12, "pts": [[x, y]], "cor": "#ffffff"}}},
 "qc": [{"id": 1, "page": "001", "x": 40.5, "y": 12.0, "categoria": "texto", "gravidade": "media",
         "texto": "...", "estado": "aberto"|"corrigido"|"verificado"}],
 "paginas": {"001": {"aprovada": true, "visto": {id: [motivos aceitos ao aprovar]}, "mudou": nº de mudanças no desenho}},
 "provas": [...], "cliente": {...},      o que foi mandado ao cliente e a última resposta dele (prova.py)
 "historico": [{"quando": "...", "chave": "001#3", "campo": "translation", "antes": "...", "depois": "..."}]
}

O que a detecção e a IA geraram nunca é alterado: as edições são aplicadas por cima (ver edicao.py), então
desfazer é só voltar atrás aqui. A pilha de desfazer fica em work/desfazer.json e sobrevive a fechar o programa.
"""
import json, threading, time
from pathlib import Path

from .documento import gravar

CAMPOS_TEXTO = ("translation", "short", "action", "ocr_fixed")
CAMPOS_FORMA = ("font", "quadro", "desl", "giro", "tamanho", "cor", "borda", "modo", "caixa")
SEM_DESENHO = ("estado", "nota", "visto")        # mudar isto não muda a página
PRIMEIRO_NOVO = 1001                    # ids das caixas criadas à mão; os da detecção ficam abaixo
JUNTA_S = 4.0                           # mudanças seguidas no mesmo campo (digitar, empurrar) viram um passo só
MAX_PASSOS = 300

TRAVA = threading.RLock()              # a interface atende pedidos em paralelo


def caminho(work: Path) -> Path:
    return Path(work) / "revisao.json"


def ler(work: Path) -> dict:
    try:
        d = json.loads(caminho(work).read_text(encoding="utf-8"))
    except Exception:
        d = {}
    for k, v in (("itens", {}), ("novos", {}), ("pincel", {}), ("qc", []), ("paginas", {}), ("historico", [])):
        d.setdefault(k, v)
    return d


def salvar(work: Path, d: dict):
    Path(work).mkdir(parents=True, exist_ok=True)
    gravar(caminho(work), json.dumps(d, ensure_ascii=False, indent=1))


def chave(page, id_):
    return f"{page}#{id_}"


def aprovada(d, page):
    return bool(d["paginas"].get(page, {}).get("aprovada"))


# ------------------------------------------------------------------ mudanças e desfazer
def _foto(d):
    """Tudo que pode ser desfeito, achatado em {caminho: valor}."""
    f = {("itens", k, c): v for k, it in d["itens"].items() for c, v in it.items() if c != "comentarios"}
    f.update({("novos", k): v for k, v in d["novos"].items()})
    f.update({("pincel", p, n): v for p, tr in d["pincel"].items() for n, v in tr.items()})
    return f


def _por(d, cam, valor):
    alvo = d[cam[0]]
    if len(cam) == 3:
        alvo = alvo.setdefault(cam[1], {})
    if valor is None:
        alvo.pop(cam[-1], None)
        if len(cam) == 3 and not alvo:
            d[cam[0]].pop(cam[1], None)
    else:
        alvo[cam[-1]] = valor


def _muda_desenho(cam):
    return not (cam[0] == "itens" and cam[2] in SEM_DESENHO)


def _mexeu(d, page, cams):
    """A página vai ficar diferente: quem aprovou viu a antiga, e o desenho gravado deixou de valer (ver desenho.atrasada)."""
    cams = [c for c in cams if _muda_desenho(c)]
    if not cams:
        return
    pg = d["paginas"].setdefault(page, {}); pg["mudou"] = pg.get("mudou", 0) + 1
    if pg.get("aprovada"):
        pg["aprovada"] = False
    for c in cams:                                          # o que a pessoa aceitou ao aprovar era o texto de antes
        pg.get("visto", {}).pop(c[1].split("#")[-1] if c[0] != "pincel" else None, None)


def aprovar(work: Path, pags, ok=True):
    """pags = {página: {id: [códigos dos motivos à vista]}}. Aprovar aceita as dúvidas daquela página: elas saem da fila."""
    def fn(d):
        for pg, visto in pags.items():
            p = d["paginas"].setdefault(pg, {}); p["aprovada"] = ok; p.pop("visto", None)
            if ok and visto:
                p["visto"] = visto
    alterar(work, fn)


def _pilha(work):
    try:
        return json.loads((Path(work) / "desfazer.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"passos": [], "pos": 0}


def mudar(work: Path, page, rotulo, fn, autor="você", juntar=False):
    """fn(d) altera o dicionário da revisão. O que mudou vira um passo de desfazer. Devolve o que fn devolver.
    juntar: soma ao passo anterior (ex.: a leitura do texto de uma caixa recém-criada)."""
    with TRAVA:
        d = ler(work); antes = _foto(json.loads(json.dumps(d)))      # cópia: fn mexe nos objetos de d
        r = fn(d); depois = _foto(d)
        mud = [[list(c), antes.get(c), depois.get(c)] for c in dict.fromkeys([*antes, *depois]) if antes.get(c) != depois.get(c)]
        if mud:
            agora = time.strftime("%Y-%m-%d %H:%M:%S")
            for cam, a, b in mud:
                if cam[0] == "itens" and cam[2] not in ("quadro", "desl", "ia", "visto"):
                    d["historico"].append({"quando": agora, "chave": cam[1], "campo": cam[2], "antes": a, "depois": b, "autor": autor})
            d["historico"] = d["historico"][-2000:]
            _empilhar(work, page, rotulo, mud, juntar)
            _mexeu(d, page, [c for c, _, _ in mud])
        salvar(work, d)
        return r


def _empilhar(work, page, rotulo, mud, juntar):
    p = _pilha(work); passos = p["passos"][:p["pos"]]; ult = passos[-1] if passos else None
    seguido = ult and time.time() - ult["t"] < JUNTA_S and all(m[0][0] == "itens" for m in mud) \
        and [m[0] for m in ult["mud"]] == [m[0] for m in mud]
    if ult and (seguido or juntar) and ult["pagina"] == page:
        velhas = {tuple(m[0]): m for m in ult["mud"]}
        for m in mud:
            if tuple(m[0]) in velhas:
                velhas[tuple(m[0])][2] = m[2]
            else:
                ult["mud"].append(m)
        ult["t"] = time.time()
    else:
        passos.append({"rotulo": rotulo, "pagina": page, "t": time.time(), "mud": mud})
    passos = passos[-MAX_PASSOS:]
    gravar(Path(work) / "desfazer.json", json.dumps({"passos": passos, "pos": len(passos)}, ensure_ascii=False))


def ultimo(work):
    """Último passo feito (o próximo a ser desfeito), ou None."""
    p = _pilha(work)
    return p["passos"][p["pos"] - 1] if p["pos"] else None


def pode(work):
    """(rótulo do que será desfeito, rótulo do que será refeito); None quando não há."""
    p = _pilha(work); n = p["pos"]
    return (p["passos"][n - 1]["rotulo"] if n else None), (p["passos"][n]["rotulo"] if n < len(p["passos"]) else None)


def _andar(work, refazer):
    with TRAVA:
        p = _pilha(work); n = p["pos"]
        if (n >= len(p["passos"])) if refazer else (n <= 0):
            return None
        passo = p["passos"][n if refazer else n - 1]; d = ler(work)
        for cam, a, b in passo["mud"]:
            _por(d, cam, b if refazer else a)
        _mexeu(d, passo["pagina"], [m[0] for m in passo["mud"]])
        p["pos"] = n + 1 if refazer else n - 1
        salvar(work, d); gravar(Path(work) / "desfazer.json", json.dumps(p, ensure_ascii=False))
        return {"rotulo": passo["rotulo"], "pagina": passo["pagina"], "desenho": any(_muda_desenho(m[0]) for m in passo["mud"])}


def desfazer(work: Path):
    return _andar(work, False)


def refazer(work: Path):
    return _andar(work, True)


ROTULOS = {"translation": "tradução", "short": "versão curta", "ocr_fixed": "texto original", "action": "o que fazer com o texto",
           "font": "fonte", "quadro": "posição do texto", "desl": "posição do texto", "caixa": "maiúsculas", "ia": "tradução pela IA", "giro": "giro", "tamanho": "tamanho da letra", "cor": "cor da letra",
           "borda": "contorno", "modo": "estilo", "estado": "estado", "nota": "nota"}


def editar(work: Path, page, id_, mudancas: dict, autor="você"):
    """Aplica mudanças num item. Valor None = volta ao que a IA ou o programa escolheu."""
    k = chave(page, id_)

    def fn(d):
        it = d["itens"].setdefault(k, {})
        for campo, valor in mudancas.items():
            if campo == "comentario":
                it.setdefault("comentarios", []).append({"autor": autor, "texto": valor, "quando": time.strftime("%Y-%m-%d %H:%M:%S")})
            elif valor is None:
                it.pop(campo, None)
            else:
                it[campo] = valor
        return dict(it)
    campos = [c for c in mudancas if c != "comentario"]
    return mudar(work, page, ROTULOS.get(campos[0], campos[0]) if campos else "comentário", fn, autor)


def alterar(work: Path, fn):
    """Muda QC, aprovação etc., que não entram no desfazer."""
    with TRAVA:
        d = ler(work); r = fn(d); salvar(work, d)
        return r


# ------------------------------------------------------------------ aplicar por cima da IA
def aplicar(res: dict, pages, work: Path, lint=None, d=None):
    """Sobrepõe as edições humanas às respostas da IA. res = {(page, id): item da IA}. Devolve quantos textos."""
    d = d or ler(work)
    ocr = {(p["page"], it["id"]): it for p in pages for it in p["items"]}
    n = 0
    for k, ed in d["itens"].items():
        if not any(c in ed for c in CAMPOS_TEXTO):
            continue
        page, _, id_ = k.partition("#")
        key = (page, int(id_))
        if key not in ocr:
            continue
        r = res.get(key) or {"page": page, "id": int(id_), "ocr_fixed": ocr[key]["ocr"], "action": "translate",
                             "translation": "", "short": "", "confidence": 0.0, "needs_image": False, "note": "", "is_sfx": False}
        r = dict(r)
        r.setdefault("translation_ia", r.get("translation", ""))
        for c in CAMPOS_TEXTO:
            if c in ed and ed[c] is not None:
                r[c] = ed[c]
        if "translation" in ed and "short" not in ed:
            r["short"] = ed["translation"]          # a versão curta antiga da IA não vale mais
        r["confidence"] = 1.0; r["humano"] = True
        r["lint"] = lint(r) if lint and r["action"] == "translate" else []
        res[key] = r; n += 1
    return n


def prontos(d):
    """{(página, id): tradução} dos textos que a pessoa já resolveu no editor: a IA não precisa deles ("" = não se traduz)."""
    out = {}
    for k, e in d["itens"].items():
        page, _, id_ = k.partition("#"); ac = e.get("action", "translate")
        if e.get("apagada") or ac != "translate":
            out[page, int(id_)] = ""
        elif (e.get("translation") or "").strip():
            out[page, int(id_)] = " ".join(e["translation"].split())
    return out


def fontes(fonts: dict, work: Path, d=None):
    """Fonte escolhida à mão no modo Letreiramento."""
    for k, ed in (d or ler(work))["itens"].items():
        if ed.get("font"):
            page, _, id_ = k.partition("#")
            key = (page, int(id_))
            if key in fonts:
                fonts[key] = dict(fonts[key], font=ed["font"], font_src="manual")
