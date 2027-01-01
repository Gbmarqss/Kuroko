"""Gastar menos IA: o que se resolve no próprio computador não é pedido, e o que é pedido volta sem repetição.

  * de_graca: reticências, "!", "?!", texto em ideogramas num capítulo em inglês e mancha sem letra não precisam de tradutor.
  * precisa_ver: o recorte de imagem só acompanha o texto que nenhuma das duas leituras locais conseguiu ler.
  * cabe: quantas letras o balão comporta, para a tradução já nascer do tamanho certo.
  * SCHEMA / expandir: a IA devolve só a tradução e as exceções; o resto é completado aqui.
"""
import math, re

import cv2
import numpy as np

from .duvidas import parece_letra
from .lang import LAT, asiaticos, sem_latim
from .ocr import _zipf, fix_glued, unknown_words

LETRA = re.compile(rf"[{LAT}0-9]")
REF = {"type": "object", "properties": {"ref": {"type": "string"}, "t": {"type": "string"}}, "required": ["ref", "t"], "additionalProperties": False}
REFS = {"type": "array", "items": {"type": "string"}}
DUVIDA = {"type": "object", "properties": {"ref": {"type": "string"}, "ver": {"type": "string", "enum": ["cena", "leitura"]}, "nota": {"type": "string"}},
          "required": ["ref", "ver", "nota"], "additionalProperties": False}
GLOSS = {"type": "object", "properties": {"term": {"type": "string"}, "pt": {"type": "string"}}, "required": ["term", "pt"], "additionalProperties": False}
SCHEMA = {"type": "object",
          "properties": {"items": {"type": "array", "items": REF}, "fora": REFS, "sfx": REFS, "ocr": {"type": "array", "items": REF},
                         "curtas": {"type": "array", "items": REF}, "duvidas": {"type": "array", "items": DUVIDA},
                         "glossary": {"type": "array", "items": GLOSS}, "chapter_summary": {"type": "string"}},
          "required": ["items", "fora", "sfx", "ocr", "curtas", "duvidas", "glossary", "chapter_summary"], "additionalProperties": False}
SAIDA = """Formato da resposta (JSON, sem repetir o que não mudou). ref é o código entre colchetes, ex.: "003#5":
- items: {ref, t} com a tradução de cada texto traduzido.
- fora: refs do que NÃO se traduz. Todo texto recebido aparece em items ou em fora.
- sfx: refs que são onomatopeia/efeito sonoro.
- ocr: {ref, t} com o original corrigido, SÓ quando a leitura tinha erro. Espaço faltando não conta.
- curtas: {ref, t} com uma versão mais curta, SÓ para texto marcado com "cabe N" cuja tradução passou de N letras.
- duvidas: {ref, ver, nota} SÓ quando olhar a imagem mudaria a tradução: ver="cena" (quem fala, gênero, objeto) ou
  ver="leitura" (OCR ilegível). Nunca deixe de fora em silêncio um pedaço de um texto: se não entendeu (ex.: "100 111"
  no lugar de "I'LL GO"), traduza o resto e ponha aqui com ver="leitura". Na maioria dos capítulos fica vazio ou quase.
- glossary: só termos novos, que ainda não estão no glossário. chapter_summary: 1 ou 2 frases.
"""


# ------------------------------------------------------------------ o que não precisa de IA
def so_sinais(texto):
    """"…", "？！", "000" (reticências lidas como zero) -> a pontuação normalizada. None se houver texto de verdade."""
    t = (texto or "").strip()
    if re.fullmatch(r"[0oO]{3,6}", t):
        return "..."
    t = re.sub(r"[…⋯‥]", "...", t).translate(str.maketrans("！？．。・·•～", "!?.....~"))
    t = re.sub(r"\.{2,}", "...", re.sub(r"\s+", "", t))
    return t if t and re.fullmatch(r"[.!?~♪♥♡—ー-]+", t) and re.search(r"[!?♪♥♡]|\.\.\.", t) else None


def sinais_na_imagem(crop):
    """Lê "...", "!", "?" e combinações pela forma, que o OCR costuma devolver como vazio. None se não for só isso."""
    g = np.array(crop.convert("L"))
    if min(g.shape) < 6:
        return None
    borda = np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])
    if np.median(borda) < 128:
        g = 255 - g
    m = (g < 120).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    H, W = g.shape; cs = []
    for k in range(1, n):
        x, y, w, h, a = (int(v) for v in st[k])
        if a < max(6, .0006 * H * W):
            continue
        if x <= 0 or y <= 0 or x + w >= W or y + h >= H:          # encosta na borda: contorno do balão ou desenho
            return None
        cs.append((x, y, w, h, a / (w * h)))
    if not 1 < len(cs) <= 12:
        return None
    cs.sort(); cols = []
    for c in cs:
        if cols and c[0] < max(q[0] + q[2] for q in cols[-1]) - 1:
            cols[-1].append(c)
        else:
            cols.append([c])
    ponto = lambda c: .55 <= c[2] / c[3] <= 1.8 and c[4] >= .6
    out, pontos = "", []
    for col in cols:
        if len(col) == 1 and ponto(col[0]):
            out += "."; pontos.append(col[0]); continue
        if len(col) != 2:
            return None
        cima, baixo = sorted(col, key=lambda c: c[1])
        if not ponto(baixo) or baixo[1] < cima[1] + .85 * cima[3] or cima[3] < 1.6 * baixo[3]:
            return None
        pontos.append(baixo)
        if cima[3] >= 1.9 * cima[2] and cima[4] >= .45:
            out += "!"
        elif cima[3] >= .9 * cima[2] and cima[4] < .62 and cima[2] >= 1.5 * baixo[2]:
            out += "?"
        else:
            return None
    lado = [max(c[2], c[3]) for c in pontos]; pe = [c[1] + c[3] / 2 for c in pontos]
    if max(lado) > 2 * min(lado) or max(pe) - min(pe) > 1.2 * max(lado):
        return None
    return out if re.fullmatch(r"(\.{3}|\.{6})?[!?]{0,4}", out) and out else None


def _pronta(page, it, acao, texto, nota=""):
    return {"page": page, "id": it["id"], "ocr_fixed": texto or it.get("ocr", ""), "action": acao, "translation": texto if acao == "translate" else "",
            "short": "", "confidence": .95, "needs_image": False, "note": nota, "is_sfx": False, "local": True}


def de_graca(page, it, recorte=None, lang=None):
    """Resposta pronta para o texto que não precisa de IA, ou None. recorte = função que dá a imagem justa do texto;
    lang = idioma do original (sem ele, o da tarefa)."""
    ocr = it.get("ocr") or ""; balao = it["kind"] == "text_bubble"; s = so_sinais(ocr)
    if s:
        return _pronta(page, it, "translate" if balao else "keep", s)
    if "sfx_ilegivel" in it.get("flags", []):
        return None
    if not ocr.strip():
        if not balao:
            return _pronta(page, it, "keep", "", "nada legível aqui")
        s = sinais_na_imagem(recorte()) if recorte else None
        return _pronta(page, it, "translate", s) if s else None
    if not (lang in ("ja", "ko") if lang else sem_latim()) and asiaticos(ocr) and not re.search(rf"[{LAT}]{{2,}}", ocr):
        return _pronta(page, it, "keep", ocr)                # placa ou efeito no idioma do desenho original
    return None


def duvidoso(it, termos=()):
    return bool(it["flags"]) or bool(not sem_latim() and parece_letra(it["ocr"])) or (not sem_latim() and bool(unknown_words(it["ocr"], termos)))


def precisa_ver(it, outra, termos=()):
    """Vale mandar o recorte? Só se a leitura é ruim e a segunda também não presta. Palavra estranha numa leitura boa a IA
    resolve pelo texto (e, se não resolver, pede a imagem em "duvidas")."""
    if sem_latim() or not LETRA.search(it["ocr"]):
        return True
    if parece_letra(it["ocr"]) and (not LETRA.search(outra or "") or parece_letra(outra)):
        return True                                         # letra lida como número nas duas leituras
    return it["ocr_conf"] < .6 and (not LETRA.search(outra or "") or bool(unknown_words(outra, termos)))


# ------------------------------------------------------------------ tamanho do balão
def cabe(it, outros, largura):
    """Quantas letras cabem com boa leitura, ou None quando o espaço sobra. outros = demais textos da página."""
    from .encaixe import legivel
    n = len(re.sub(r"\s", "", it.get("ocr") or "")); x0, y0, x1, y1 = it["box"]
    if n < 2:
        return None
    b = it.get("bubble"); area = (x1 - x0) * (y1 - y0); ja = bool(asiaticos(it["ocr"]))
    if it["kind"] == "text_bubble" and b and not any(o is not it and o["box"][0] < b[2] and o["box"][2] > b[0] and o["box"][1] < b[3] and o["box"][3] > b[1] for o in outros):
        util = .5 * (b[2] - b[0]) * (b[3] - b[1])
    else:
        util = .9 * area
    leg = legivel(largura); s = .8 * (.85 * math.sqrt(area / n) if ja else math.sqrt(area / (n * .75))); s = max(1.15 * leg, min(s, 2 * leg))
    c = int(util / (.62 * 1.12 * s * s)); return max(4, c) if c < (2.6 if ja else 1.35) * len(it["ocr"]) else None


# ------------------------------------------------------------------ resposta enxuta -> resposta completa
def expandir(out, ocrs):
    """ocrs = {"003#5": texto lido}. Resposta no formato antigo (todos os campos em cada texto) passa como está."""
    its = out.get("items") or []
    if "fora" not in out and not any("ref" in i for i in its):
        return out
    pares = lambda k: {str(i.get("ref", "")).strip("[] "): i.get("t") or "" for i in out.get(k) or []}
    limpa = lambda k: {str(r).strip("[] ") for r in out.get(k) or []}
    t, ocr, curta = pares("items"), pares("ocr"), pares("curtas"); fora, sfx = limpa("fora"), limpa("sfx")
    duv = {str(d.get("ref", "")).strip("[] "): d for d in out.get("duvidas") or []}; novos = []
    for ref in [*t, *(r for r in sorted(fora) if r not in t)]:
        pg, _, i = ref.rpartition("#")
        if not pg or not i.isdigit():
            continue
        fica = ref in fora or not t.get(ref, "").strip(); d = duv.get(ref)
        novos.append({"page": pg, "id": int(i), "ocr_fixed": ocr.get(ref) or ocrs.get(ref, ""), "action": "keep" if fica else "translate",
                      "translation": "" if fica else t[ref], "short": curta.get(ref, ""), "confidence": .5 if d else .95, "needs_image": bool(d),
                      "note": (d or {}).get("nota", ""), "is_sfx": ref in sfx})
    return {**{k: v for k, v in out.items() if k not in SCHEMA["properties"]}, "items": novos, "glossary": out.get("glossary") or [],
            "chapter_summary": out.get("chapter_summary") or ""}


ESQUECIDO = "ficou no original dentro de um balão de fala: traduza. Só fica em \"fora\" se for nome próprio, logo ou crédito"


def esquecidos(pages, itens, termos=(), prontos=()):
    """Falas que a IA deixou no original ou não respondeu, para pedir de novo uma vez. Só balão com palavra de verdade no
    idioma de origem: nome próprio, efeito sonoro e leitura sem sentido ficam como estão."""
    if sem_latim():                                         # o leitor de japonês inventa frase onde há só desenho
        return []
    res = {(str(r["page"]), r["id"]): r for r in itens}; out = []
    nomes = {w.upper() for t in termos for w in re.findall(rf"[{LAT}]+", t)}
    for p in pages:
        for it in p["items"]:
            k = (p["page"], it["id"]); r = res.get(k)
            if k in prontos or it["kind"] != "text_bubble" or r and (r["action"] != "keep" or r.get("is_sfx") or r.get("local")):
                continue
            o = fix_glued((r or {}).get("ocr_fixed") or it["ocr"])
            if any(w.upper() not in nomes and _zipf(w.lower()) >= 3.5 for w in re.findall(rf"(?<![{LAT}-])[{LAT}]{{2,}}", o)):
                out.append({"page": p["page"], "id": it["id"], "ocr_fixed": o, "action": "keep", "translation": "", "short": "",
                            "confidence": .5, "needs_image": False, "note": ESQUECIDO, "is_sfx": False, "esquecido": True})
    return out


def textos(pages):
    return {f'{p["page"]}#{it["id"]}': fix_glued(it["ocr"]) for p in pages for it in p["items"]}


def glossario_util(termos, pages, limite=40):
    """Glossário grande: só os termos que aparecem no trecho (o OCR pode grudar palavras, então compara sem espaço)."""
    if len(termos) <= limite:
        return termos
    junto = re.sub(r"\s", "", " ".join(it["ocr"] for p in pages for it in p["items"])).lower()
    return [g for g in termos if re.sub(r"\s", "", g.get("term", "")).lower() in junto]
