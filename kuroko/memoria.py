"""Memória da obra: o que a pessoa corrige vira regra para os próximos capítulos. Tudo por comparação, sem IA.

  - estilo: escolhas da obra (você ou tu, honoríficos, um recado livre), em biblia.json["estilo"];
  - correções: trechos que a IA traduziu e a pessoa trocou, lidos das edições dos capítulos na hora do pedido;
  - termos: a troca de um termo do glossário num balão é percebida e pode valer para a obra toda.
"""
import difflib, json, re
from pathlib import Path

from . import revisao
from .lang import dst
from .roteiro import comparavel, em_vigor, original

ESTILO = {"tratamento": ("voce", "tu"), "honorificos": ("manter", "adaptar")}
MAX_RECADO = 600
MAX_CORRECOES, MAX_LETRAS = 12, 160
HONORIFICO = re.compile(r"-(SAN|KUN|CHAN|SAMA|SENPAI|SENSEI|DONO|NIM|SSI)\b", re.I)
_LIGACAO = set("O A OS AS UM UMA DO DA DOS DAS NO NA NOS NAS AO À AOS ÀS PELO PELA DE EM ESSE ESSA ESTE ESTA THE AN".split())


# ------------------------------------------------------------------ estilo
def conferir_estilo(d: dict) -> dict:
    """Só os campos conhecidos, com valores válidos. Vazio = a IA decide."""
    out = {k: d[k] for k, ops in ESTILO.items() if d.get(k) in ops}
    recado = str(d.get("recado") or "").strip()
    if len(recado) > MAX_RECADO:
        raise ValueError(f"o recado para a IA passa de {MAX_RECADO} letras")
    return {**out, **({"recado": recado} if recado else {})}


def estilo_para_ia(estilo: dict) -> str:
    e = estilo or {}; r = []
    if dst() == "pt-br" and e.get("tratamento") == "voce":
        r.append("Tratamento: use VOCÊ e as formas dele (SEU, SUA). Nunca TU, TEU, TUA, CONTIGO.")
    if dst() == "pt-br" and e.get("tratamento") == "tu":
        r.append("Tratamento: entre os personagens use TU, com o verbo concordando (TU SABES), e TEU, TUA, CONTIGO; VOCÊ, não.")
    if e.get("honorificos") == "manter":
        r.append("Honoríficos do original (-san, -kun, -chan, -sama, -senpai, -nim...): mantenha.")
    if e.get("honorificos") == "adaptar":
        r.append("Honoríficos (-san, -kun, -chan, -sama, -senpai, -nim...): não use; passe a relação pelo tom ou por um tratamento do idioma de destino.")
    if e.get("recado"):
        r.append("Recado de quem edita a obra: " + " ".join(e["recado"].split()))
    return "Estilo desta obra (vale mais que as regras gerais):\n" + "\n".join("- " + x for x in r) + "\n\n" if r else ""


def fora_do_estilo(texto: str, estilo: dict) -> list:
    e, t, out = estilo or {}, texto or "", []
    if dst() == "pt-br":
        if e.get("tratamento") == "voce" and (m := re.search(r"\b(TU|CONTIGO|TEUS?|TUAS?)\b", t, re.I)):
            out.append(f"estilo da obra: “{m[0]}”, mas o tratamento é você")
        if e.get("tratamento") == "tu" and (m := re.search(r"\bVOCÊ\b", t, re.I)):
            out.append(f"estilo da obra: “{m[0]}”, mas o tratamento é tu")
    if e.get("honorificos") == "adaptar" and (m := HONORIFICO.search(t)):
        out.append(f"estilo da obra: honorífico “{m[0]}”")
    return out


# ------------------------------------------------------------------ correções como exemplo
def correcoes(work: Path, n=MAX_CORRECOES) -> list:
    """[(original, tradução da IA, tradução da pessoa)] das últimas correções na obra, da mais antiga para a mais nova."""
    caps = Path(work).resolve().parents[1]; achadas = []
    for w in (caps.glob("cap*/work") if caps.name == "capitulos" else [Path(work)]):
        d = revisao.ler(w)
        its = {k: e for k, e in d["itens"].items() if e.get("translation") and e.get("action", "translate") == "translate" and not e.get("apagada")}
        if not its:
            continue
        quando = {h["chave"]: h["quando"] for h in d["historico"] if h["campo"] == "translation"}
        try:
            ia = {revisao.chave(r["page"], r["id"]): r for r in json.loads((w / "respostas.json").read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            continue
        for k, e in its.items():
            r = ia.get(k)
            if r and r.get("action") == "translate" and r.get("translation") and comparavel(" ".join(r["translation"].split())).upper() != comparavel(" ".join(e["translation"].split())).upper():
                achadas.append((quando.get(k, ""), *(" ".join(str(t).split())[:MAX_LETRAS] for t in (e.get("ocr_fixed") or r.get("ocr_fixed", ""), r["translation"], e["translation"]))))
    unicas = {(o, h): (o, i, h) for _, o, i, h in sorted(achadas)}
    return list(unicas.values())[-n:] if n else list(unicas.values())


def correcoes_para_ia(lista) -> str:
    if not lista:
        return ""
    return ("Traduções suas que a pessoa corrigiu nesta obra (aprenda as escolhas dela, sem copiar onde não cabe):\n"
            + "\n".join(f"{o} => você: {i} | ela trocou por: {h}" for o, i, h in lista) + "\n\n")


# ------------------------------------------------------------------ termos
def _padrao(t, plural=False):
    p = r"\s+".join(map(re.escape, t.split()))
    return re.compile(rf"(?<!\w){p}{'(?:s|es)?' if plural else ''}(?!\w)" if re.search(r"[A-Za-zÀ-ÿ]", t) else p, re.I)


def tem(termo, texto, plural=False):
    return bool(termo.strip() and _padrao(termo, plural).search(texto or ""))


def trocar(texto, de, para):
    """Troca o termo mantendo a caixa de cada lugar."""
    def f(m):
        letras = [c for c in m[0] if c.isalpha()]
        return para.upper() if len(letras) > 1 and all(c.isupper() for c in letras) else para
    return _padrao(de).sub(f, texto)


def _palavras(t):
    return [p for p in re.findall(r"[\w'-]+", t)]


def sugerir(ia: str, pessoa: str, orig: str, glossario):
    """A pessoa trocou a tradução de um termo do glossário? {term, de, para} ou None.
    Só quando a troca é limpa: exatamente aquele termo virou outra coisa, no meio de uma frase que continua lá."""
    a, b = _palavras(ia or ""), _palavras(pessoa or "")
    termos = [(g["term"], g.get("pt") or g.get("translation") or "") for g in glossario]
    termos = [(t, pt) for t, pt in termos if t and pt and tem(t, orig, True) and not tem(pt, pessoa)]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [p.upper() for p in a], [p.upper() for p in b], autojunk=False).get_opcodes():
        if op != "replace":
            continue
        x, y = a[i1:i2], b[j1:j2]
        while len(x) > 1 and len(y) > 1 and x[0].upper() in _LIGACAO and y[0].upper() in _LIGACAO:     # "A GUILDA" -> "O GRÊMIO"
            x, y = x[1:], y[1:]
        for t, pt in termos:
            if [p.upper() for p in x] == [p.upper() for p in _palavras(pt)] and 0 < len(y) <= 4:
                novo = " ".join(y)
                if novo.isupper() and not pt.isupper():          # balão em maiúsculas; o glossário não
                    novo = " ".join(p if p.lower() in ("de", "da", "do", "das", "dos", "e") else p[:1].upper() + p[1:].lower() for p in novo.lower().split()) if pt[:1].isupper() else novo.lower()
                return {"term": t, "de": pt, "para": novo}
    return None


def trocas(pags, term, de, para):
    """Textos em que o original tem o termo e a tradução ainda usa a forma antiga. pags = app._paginas."""
    out = []
    for p in pags:
        for it in p["itens"]:
            antes = em_vigor(it)
            if antes and tem(term, original(it), True) and tem(de, antes) and (depois := trocar(antes, de, para)) != antes:
                out.append({"pagina": p["id"], "id": it["id"], "rot": it["rot"], "original": original(it), "antes": antes, "depois": depois})
    return out


def por_termo(glossario: list, term: str, pt: str) -> list:
    """Glossário com o termo atualizado, ou acrescentado no fim."""
    novo = [dict(g) for g in glossario]
    for g in novo:
        if g.get("term", "").strip().lower() == term.strip().lower():
            g.pop("translation", None); g["pt"] = pt
            return novo
    return novo + [{"term": term.strip(), "pt": pt}]
