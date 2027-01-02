"""Fila de revisão: quais textos merecem um olho humano, e por quê. Só comparação, sem gastar IA.

A confiança que a IA dá a si mesma quase nunca acusa erro (num capítulo real de 146 textos, não acusou nenhum).
Então cada texto é comparado com o que dá para conferir por regra: glossário, números, negação, pergunta, tamanho da
frase, o mesmo original traduzido de outro jeito, leitura refeita, encaixe no balão.

Cada motivo tem um código. Ao marcar o texto como conferido, os códigos vistos ficam em revisao.json["visto"]: ele só
volta à fila se aparecer um motivo novo (por exemplo, a tradução corrigida não coube).
"""
import difflib, re, statistics, unicodedata
from collections import Counter

from .lang import LAT, asiaticos, base, dst, src
from .memoria import tem

GRAVES = {"sem_traducao", "nao_coube", "no_original"}       # não dá para entregar assim
DO_DESENHO = {"nao_coube", "letra_pequena"}                 # só se sabe depois de desenhar de novo
PRONTOS = ("revisado", "aprovado")
CONFIANCA = .6
LETRA, LETRA_CAP = .55, .6                                  # perto da letra original (corte de qa.py) e da letra comum do capítulo

_NEGA = {"en": re.compile(r"\b(?:NOT|NEVER|NOTHING|NOBODY|NO ?ONE|NONE|NEITHER|NOR|WITHOUT|CANNOT|\w+N['’]T)\b", re.I),
         "pt-br": re.compile(r"\b(?:N[ÃA]O|NUNCA|JAMAIS|NADA|NINGU[ÉE]M|NENHUM(?:A)?|NEM|SEM|N[ÉE]|IMPOSS[ÍI]VEL|INCAPAZ\w*|IN[ÚU]TIL|PAR\w+|DEIX\w+|DUVIDO|FALTA\w*)\b", re.I)}
# "don't you?", "isn't it?", "why don't we": negação que some na tradução sem mudar o sentido
_NEGA_SOLTA = re.compile(r"\b(?:WHY|UNTIL|CAN['’]T (?:WAIT|HELP)|(?:DO|IS|ARE|WAS|WERE|DID|DOES|HAVE|HAS|CA|WO|WOULD|COULD|SHOULD|AI)N['’]T (?:YOU|IT|WE|I|HE|SHE|THEY|THAT|THIS|THERE))\b", re.I)
# quem fala ou ouve virou mulher na tradução; o inglês ("THANK YOU", "I'M LOST") não diz e a IA só lê o texto
_ELA = re.compile(r"\b(OBRIGADA|(?:(?:EU|VOC[ÊE]) (?:TAMB[ÉE]M )?)?(?:ESTOU|T[ÔO]|FIQUEI|FICO|SOU|ESTAVA|ANDO|(?<=VOC[ÊE] )(?:EST[ÁA]|FICOU|PARECE)|(?<=VOC[ÊE] TAMB[ÉE]M )(?:EST[ÁA]|FICOU|PARECE))"
                  r"(?: (?:MUITO|BEM|T[ÃA]O|MEIO|UM POUCO|S[ÓO]))? (?:\w{2,}[AI]DA|CANSADA|SOZINHA|PRONTA))\b", re.I)


def _limpo(t):
    """Para comparar: sem acento, caixa, pontuação nem espaço repetido."""
    t = "".join(c for c in unicodedata.normalize("NFKD", t or "") if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", t.upper()))


_SERVE = {"OH", "AH", "OK", "UH", "EH", "HA", "HAHA", "HMM"}          # escreve-se igual nos dois idiomas


def palavras_de_fora(texto, nomes=(), de=None, para=None):
    """Palavras comuns no idioma de origem que não servem no de destino: "YES", "BYE". "AH", "NÃO" e nomes próprios ficam de fora."""
    from wordfreq import zipf_frequency as z
    de, para = base(de or src()), base(para or dst())
    return [w for w in re.findall(rf"(?<![{LAT}'’-])[{LAT}]{{2,}}", texto or "")
            if w.upper() not in nomes and w.upper() not in _SERVE and z(w.lower(), de) >= 3.5 and z(w.lower(), de) - z(w.lower(), para) >= .5]


def parece_letra(texto):
    """"100 111" no meio de uma fala: I, L, O e G lidos como número ("I'LL GO!"). Um "100" sozinho é número mesmo. Devolve o trecho, ou ""."""
    t = texto or ""; m = re.search(r"(?<![\w.,$%])(?:[01]{2,}(?:[ '!]+[01]{2,})+|1{3,})(?![\w%]|[.,]\d)", t)
    return m[0].strip(" ,.'!") if m and len(re.findall(r"[A-Za-z]", t)) >= 3 else ""


def _numeros(t):
    """Números que têm de aparecer iguais na tradução. Fica fora o que muda de forma: 10万 (100 mil), 11月 (novembro), 120O (leitura)."""
    t = re.sub(r"(?<=\d)[.,\s](?=\d{3}(?!\d))", "", unicodedata.normalize("NFKC", t or ""))
    return re.findall(r"(?<![A-Za-z\d])\d+(?![A-Za-z\d百千万億兆割月백천만억월])", t)


_EXTENSO = {"pt-br": "UM|UMA DOIS|DUAS TRES QUATRO CINCO SEIS SETE OITO NOVE DEZ ONZE DOZE", "en": "ONE|A|AN TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE"}


def _tem_numero(n, texto, para):
    """O número aparece, em algarismos ou por extenso (até 12)?"""
    if n in _numeros(texto) or para not in _EXTENSO and len(n) == 1:
        return True
    nomes = _EXTENSO.get(para, "").split(); v = int(n)
    return 0 < v <= len(nomes) and bool(set(nomes[v - 1].split("|")) & set(_limpo(texto).split()))


def _palavras(t):
    return re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", t or "")


def _som(t):
    """Som escrito em kana, fora da lista de SFX da IA: ガッ, シャコーン. Letra miúda ali é escolha, não erro."""
    k = re.sub(r"[^\u3041-\u3096\u30a1-\u30fa]", "", t)
    return bool(k) and not re.search(r"[\u4e00-\u9fff]", t) and (len(k) <= 2 or len(k) <= 6 and not re.search(r"[\u3041-\u3096]", k))


def _tamanho(t):
    """Tamanho em palavras. Japonês e chinês não separam palavras: cada uma tem perto de 2 letras."""
    n = asiaticos(t or "")
    return round(n / 2) if n else len(_palavras(t))


def _usa(pt, texto):
    """O texto usa o termo? Aceita o nome encurtado ("Escola Dokoka"), derivado ("plantonista") ou esticado ("Eidaaai")."""
    junta = lambda x: re.sub(r"(.)\1+", r"\1", _limpo(x)); tem_ = junta(texto).split()
    for forma in re.split(r"[/;|]", re.sub(r"\(.*?\)", " ", pt)):
        ps = junta(forma).split(); fortes = [p for p in ps if len(p) > 3] or ps
        if fortes and sum(any(q.startswith(p[:5]) for q in tem_) for p in fortes) * 2 >= len(fortes):
            return True
    return False


def iguais(textos):
    """{original: tradução mais usada} dos originais repetidos com mais de uma tradução. textos = [(original, tradução)]."""
    grupos = {}
    for o, t in textos:
        if _tamanho(o) >= 3 and _limpo(t):
            grupos.setdefault(_limpo(o), []).append(t)
    out = {}
    for o, ts in grupos.items():
        n = Counter(_limpo(t) for t in ts)
        if len(n) > 1:
            out[o] = next(t for t in ts if _limpo(t) == n.most_common(1)[0][0])
    return out


def motivos(i, glossario=(), repetidos=None, letra=0, de="en", para="pt-br"):
    """[{"cod", "texto", "grave"}] de um texto. i = original, bruto (como o OCR leu), texto, acao, balao (está num balão?),
    sfx, confianca, humano, lint, coube, tamanho, tamanho_original. letra = tamanho de letra comum no capítulo."""
    out, o, t = [], i.get("original") or "", i.get("texto") or ""
    por = lambda cod, txt, **mais: out.append({"cod": cod, "texto": txt, "grave": cod in GRAVES, **mais})
    if i["acao"] == "pendente" or (i["acao"] == "translate" and not t.strip()):
        por("sem_traducao", "sem tradução"); return out
    if i["acao"] == "keep":
        if i.get("sfx") or i.get("humano"):
            return out
        latim = not asiaticos(o) and {de, para} <= {"en", "pt-br", "es"}
        nomes = {p for g in glossario or () for p in _limpo(g.get("term", "")).split()}
        deixadas = palavras_de_fora(o, nomes, de, para) if latim else []
        if i.get("balao") and (_tamanho(o) >= 3 or deixadas):
            por("no_original", "balão deixado no idioma original")
        elif not i.get("balao") and len(deixadas) >= 3 and ":" not in o:          # "TRANSLATION: ..." é crédito
            por("fora_no_original", "texto fora do balão deixado no idioma original")
        return out
    if i["acao"] != "translate":
        return out
    if i.get("coube") is False:
        por("nao_coube", "não coube no balão")
    elif not i.get("sfx") and not _som(o) and i.get("tamanho") and i["tamanho"] < min(LETRA * (i.get("tamanho_original") or 0), LETRA_CAP * (letra or 0)):
        por("letra_pequena", "letra pequena demais para ler")
    for l in i.get("lint") or []:
        por("regra:" + l, l)
    if i.get("confianca") is not None and i["confianca"] < CONFIANCA and not i.get("humano"):
        por("confianca", f"a IA não teve certeza ({round(i['confianca'] * 100)}%)")
    for g in glossario or ():
        pt = g.get("pt") or g.get("translation") or ""
        if pt and tem(g.get("term", ""), o, True) and not _usa(pt, t):
            por(f"glossario:{g['term']}={pt}", f"glossário: {g['term']} é “{pt}”", term=g["term"], pt=pt)
    if i.get("sfx"):
        return out
    faltam = [n for n in _numeros(o) if not _tem_numero(n, t, para)]
    if faltam:
        letras = parece_letra(o)
        if letras and letras.replace(" ", "") == faltam[0]:
            por("leitura", f"“{letras}” pode ser letra lida como número: veja no balão se falta uma fala")
        else:
            por("numero:" + faltam[0], f"o número {faltam[0]} não está na tradução")
    if ("?" in unicodedata.normalize("NFKC", o)) and "?" not in t:
        por("pergunta", "o original é uma pergunta")
    if de in _NEGA and para in _NEGA and _NEGA[de].search(o) and not _NEGA_SOLTA.search(o) and not _NEGA[para].search(t):
        por("negacao", "o original tem negação")
    if para == "pt-br" and (m := _ELA.search(t)):
        por("genero", f"“{m[1].lower()}” só serve se for mulher: confira a cena")
    if t.count('"') % 2:
        por("aspas", "aspas abertas e não fechadas")
    if _tamanho(o) >= 3 and _limpo(o) == _limpo(t):
        por("igual", "ficou igual ao original")
    a, b = _tamanho(o), len(_palavras(t))
    if (a >= 6 and b < a * .2) or (a >= 8 and b < a * .4) or (a >= 12 and b < a * .5):
        por("curta", "tradução bem mais curta que o original")
    if b >= 8 and b > a * 2.2 and a >= 2:
        por("longa", "tradução bem mais longa que o original")
    if repetidos and (usual := repetidos.get(_limpo(o))) and _limpo(usual) != _limpo(t):
        por("diferente", f"a mesma fala está de outro jeito no capítulo: “{usual}”", usar=usual)
    bruto = i.get("bruto") or ""
    if len(_limpo(o)) >= 8 and bruto and not any(m["cod"] == "leitura" for m in out) and difflib.SequenceMatcher(None, _limpo(bruto).replace(" ", ""), _limpo(o).replace(" ", ""), autojunk=False).ratio() < .6:
        por("leitura", "leitura do original incerta")
    return out


def contexto(trad, rep, itens, bib):
    """O que só se sabe olhando o capítulo inteiro. trad e rep: {(página, id): resposta da IA / linha do relatório}; itens: revisao["itens"]."""
    falas = []
    for (pg, id_), t in trad.items():
        ed = itens.get(f"{pg}#{id_}", {})
        if (ed.get("action") or t.get("action")) == "translate" and not ed.get("apagada"):
            falas.append((ed.get("ocr_fixed") or t.get("ocr_fixed", ""), ed.get("translation", t.get("translation")) or ""))
    return {"glossario": bib.get("glossary") or [], "repetidos": iguais([f for f in falas if f[1].strip()]), "letra": statistics.median([r["size"] for r in rep.values() if r.get("size")] or [0]),
            "de": bib.get("lang", "en"), "para": bib.get("lang_dst", "pt-br")}


def do_item(it, ctx):
    """motivos() para um texto como o editor o recebe (app._paginas), com as edições da pessoa por cima."""
    ed = it["editado"]; humano = "translation" in ed
    return motivos({"original": ed.get("ocr_fixed") or it["ocr"], "bruto": "" if "ocr_fixed" in ed else it["ocr_bruto"], "texto": (ed["translation"] if humano else it["traducao"]) or "",
                    "acao": ed.get("action") or ("translate" if humano and it["acao"] == "pendente" else it["acao"]), "balao": it["tipo"] == "text_bubble", "sfx": it["sfx"],
                    "confianca": it["confianca"], "humano": humano or "action" in ed, "lint": it["lint"], "coube": it["coube"], "tamanho": it["tamanho"],
                    "tamanho_original": it["tamanho_original"]}, **ctx)


def na_fila(motivos_, estado, visto=None, na_pagina=None):
    """O texto ainda pede conferência? visto = códigos que a pessoa já tinha diante dela ao conferir (None: capítulos antigos);
    na_pagina = os que ela aceitou ao aprovar a página inteira."""
    if na_pagina is not None and all(m["cod"] in na_pagina and m["cod"] != "sem_traducao" for m in motivos_):
        return False
    if estado not in PRONTOS or any(m["cod"] == "sem_traducao" for m in motivos_):      # balão vazio nunca está pronto
        return bool(motivos_)
    return visto is not None and any(m["cod"] not in visto for m in motivos_)
