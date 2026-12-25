"""Roteiro do capítulo em Word (.docx) ou planilha (.csv), para traduzir e revisar fora do Kuroko e trazer de volta.

Uma linha por texto: Código (página#número), Tipo, Original, Tradução e Observação. Na volta só a coluna Tradução
vale. A linha é achada pelo código e conferida pelo original: se as páginas mudaram de lugar no meio do caminho, o
texto certo é procurado pelo original, e o que não for achado com certeza é avisado em vez de ir para o lugar errado.
"""
import csv, io, re, unicodedata, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from . import revisao

COLUNAS = ("Código", "Tipo", "Original", "Tradução", "Observação")
LARGURAS = (1300, 1300, 4700, 4700, 2600)          # Word: vigésimos de ponto, folha A4 deitada
MAX_XML = 60_000_000
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def em_vigor(it):
    """Tradução que vale agora para um item de app._paginas."""
    ed = it["editado"]
    if ed.get("action", it["acao"]) != "translate":
        return ""
    return ed.get("translation", it["traducao"]) or ""


def original(it):
    return it["editado"].get("ocr_fixed") or it["ocr"]


def linhas(pags):
    out = []
    for p in pags:
        for it in p["itens"]:
            acao = it["editado"].get("action", it["acao"])
            obs = [it["nota"], {"keep": "fica como no original", "limpar": "só apagar o original"}.get(acao, "")]
            out.append((f"{p['id']}#{it['id']}", "som (SFX)" if it["sfx"] else "balão" if it["tipo"] == "text_bubble" else "fora do balão",
                        original(it), em_vigor(it), "; ".join(o for o in obs if o)))
    return out


# ------------------------------------------------------------------ CSV
def _celula(t):
    """Texto que começa com = + - @ seria lido como fórmula pela planilha; o apóstrofo evita."""
    return "'" + t if re.match(r"[=+\-@\t\r]", t) else t


def csv_bytes(cabecalho, tabela):
    """Ponto e vírgula e marca UTF-8: abre com dois cliques no Excel em português, com os acentos certos."""
    f = io.StringIO(); w = csv.writer(f, delimiter=";", lineterminator="\r\n"); w.writerow(cabecalho)
    w.writerows([_celula(str(c)) for c in l] for l in tabela)
    return ("\ufeff" + f.getvalue()).encode("utf-8")


def _texto(b):
    for cod in ("utf-8-sig", "utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            return b.decode(cod)
        except UnicodeDecodeError:
            continue
    raise ValueError("não consegui ler o texto do arquivo: salve como CSV UTF-8")


def _ler_csv(b):
    t = _texto(b).replace("\0", ""); cab = t.split("\n", 1)[0]; sep = max(";\t,", key=cab.count)
    try:
        return [[c[1:] if re.match(r"'[=+\-@\t\r]", c) else c for c in l] for l in csv.reader(io.StringIO(t, newline=""), delimiter=sep) if any(l)]
    except csv.Error:
        raise ValueError("o arquivo não parece ser um CSV")


# ------------------------------------------------------------------ Word
def _paragrafo(t, negrito=False, cor=None, tam=20):
    enfase = ("<w:b/>" if negrito else "") + (f'<w:color w:val="{cor}"/>' if cor else "")
    rpr = f'<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>{enfase}<w:sz w:val="{tam}"/></w:rPr>'
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    return ('<w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr>' + "<w:r><w:br/></w:r>".join(
        f'<w:r>{rpr}<w:t xml:space="preserve">{escape(p)}</w:t></w:r>' for p in t.split("\n")) + "</w:p>")


def docx_bytes(titulo, tabela):
    borda = "".join(f'<w:{l} w:val="single" w:sz="4" w:color="BFBFBF"/>' for l in ("top", "left", "bottom", "right", "insideH", "insideV"))

    def linha(celulas, cab=False):
        fundo = '<w:shd w:val="clear" w:fill="E7F1EF"/>' if cab else ""
        cs = "".join(f'<w:tc><w:tcPr><w:tcW w:w="{LARGURAS[k]}" w:type="dxa"/>{fundo}</w:tcPr>'
                     f'{_paragrafo(c, cab, "808080" if not cab and k in (0, 1, 4) else None, 18 if k in (0, 1, 4) else 22)}</w:tc>' for k, c in enumerate(celulas))
        return f'<w:tr><w:trPr><w:cantSplit/>{"<w:tblHeader/>" if cab else ""}</w:trPr>{cs}</w:tr>'
    grade = "".join(f'<w:gridCol w:w="{l}"/>' for l in LARGURAS)
    corpo = (_paragrafo(titulo, True, tam=30) + _paragrafo("Mude só a coluna Tradução. O código liga cada linha ao texto na página.", cor="808080", tam=18)
             + f'<w:tbl><w:tblPr><w:tblW w:w="{sum(LARGURAS)}" w:type="dxa"/><w:tblBorders>{borda}</w:tblBorders><w:tblLayout w:type="fixed"/>'
             + '<w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr>'
             + f'<w:tblGrid>{grade}</w:tblGrid>{linha(COLUNAS, True)}{"".join(map(linha, tabela))}</w:tbl><w:p/>')
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{W[1:-1]}"><w:body>{corpo}'
           '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="1000" w:right="1100" w:bottom="1000" w:left="1100" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>'
           '</w:body></w:document>')
    pac = "http://schemas.openxmlformats.org/package/2006"; b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="{pac}/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{pac}/relationships"><Relationship Id="rId1" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", doc)
    return b.getvalue()


def _texto_xml(el):
    """Texto de uma célula como a pessoa vê: com as mudanças controladas aceitas (o que foi riscado não entra)."""
    if el.tag in (W + "del", W + "moveFrom", W + "pPr", W + "rPr", W + "tbl"):
        return ""
    if el.tag == W + "t":
        return el.text or ""
    if el.tag in (W + "br", W + "cr"):
        return "\n"
    if el.tag == W + "tab":
        return " "
    if el.tag == W + "noBreakHyphen":
        return "-"
    return "".join(map(_texto_xml, el)) + ("\n" if el.tag == W + "p" else "")


def _ler_docx(b):
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            inf = z.getinfo("word/document.xml")
            if inf.file_size > MAX_XML:
                raise ValueError("documento grande demais")
            xml = z.read(inf)
        if b"<!DOCTYPE" in xml:              # documento do Word nunca tem; evita expansão de entidades
            raise ValueError("documento inválido")
        raiz = ET.fromstring(xml)
    except (zipfile.BadZipFile, KeyError, ET.ParseError, RuntimeError):
        raise ValueError("não consegui abrir o arquivo do Word: salve como .docx")
    return [[_texto_xml(c).strip() for c in tr.iter(W + "tc")] for tb in raiz.iter(W + "tbl") for tr in tb.findall(W + "tr")]


def ler_tabela(nome, b):
    """[[célula]] de um .docx (todas as tabelas) ou .csv."""
    ext = Path(nome or "").suffix.lower()
    if ext == ".docx" or b[:4] == b"PK\x03\x04" and ext not in (".xlsx", ".ods", ".odt"):
        return _ler_docx(b)
    if ext in (".csv", ".tsv", ".txt"):
        return _ler_csv(b)
    raise ValueError("envie um arquivo .docx ou .csv (na planilha: Salvar como, CSV)")


# ------------------------------------------------------------------ volta
def _simples(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.strip().lower()) if not unicodedata.combining(c))


def _colunas(cab, nomes):
    """{chave: índice} das colunas pelo título, aceitando sinônimos."""
    cab = [_simples(c) for c in cab]
    return {k: next(i for i, c in enumerate(cab) if c in ops) for k, ops in nomes.items() if any(c in ops for c in cab)}


def comparavel(t):
    """Para comparar: o Word troca sozinho aspas, reticências e travessões; isso não conta como edição."""
    for a, b in (("…", "..."), ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"), ("—", "-"), ("--", "-"), ("\u00a0", " ")):
        t = t.replace(a, b)
    return " ".join(t.split())


def ler_roteiro(nome, b):
    """[{codigo, original (ou None), traducao}]"""
    out, cols = [], None
    for l in ler_tabela(nome, b):
        c = _colunas(l, {"codigo": ("codigo", "code"), "original": ("original",), "traducao": ("traducao", "translation")})
        if "codigo" in c and "traducao" in c:
            cols = c; continue
        if cols and len(l) > max(cols["codigo"], cols["traducao"]) and l[cols["codigo"]].strip():
            o = cols.get("original")
            out.append({"codigo": l[cols["codigo"]].strip(), "original": l[o] if o is not None and o < len(l) else None, "traducao": " ".join(l[cols["traducao"]].split())})
    if cols is None:
        raise ValueError("não achei as colunas Código e Tradução: use o roteiro baixado daqui")
    return out


def comparar(pags, roteiro):
    """O que muda se o roteiro for aplicado. Linha sem tradução não apaga nada."""
    its = {f"{p['id']}#{it['id']}": (p["id"], it) for p in pags for it in p["itens"]}; por_original = {}
    for k, (_, it) in its.items():
        por_original.setdefault(comparavel(original(it)), []).append(k)
    mudam, iguais, vazias, perdidas = {}, 0, 0, []
    for l in roteiro:
        k = l["codigo"]; o = None if l["original"] is None else comparavel(l["original"])
        if o is not None and (k not in its or comparavel(original(its[k][1])) != o):
            cand = por_original.get(o, []); k = cand[0] if o and len(cand) == 1 else None
        if k not in its:
            if l["traducao"]:
                perdidas.append({"codigo": l["codigo"], "original": l["original"] or "", "traducao": l["traducao"]})
            continue
        pg, it = its[k]; antes = em_vigor(it)
        if not l["traducao"]:
            vazias += bool(antes)
        elif comparavel(l["traducao"]) == comparavel(antes):
            iguais += 1
        else:
            mudam[k] = {"pagina": pg, "id": it["id"], "rot": it["rot"], "original": original(it), "antes": antes, "depois": l["traducao"]}
    return {"mudam": list(mudam.values()), "iguais": iguais, "vazias": vazias, "perdidas": perdidas}


def aplicar(work, mudam, autor="você", rotulo="roteiro trazido de fora"):
    """Grava as traduções novas. Cada página é um passo de desfazer. Devolve as páginas mudadas."""
    pags = list(dict.fromkeys(m["pagina"] for m in mudam))
    for pg in pags:
        def fn(d):
            for m in mudam:
                if m["pagina"] == pg:
                    it = d["itens"].setdefault(revisao.chave(pg, m["id"]), {}); it["translation"] = m["depois"]; it.pop("short", None)
                    if it.get("action") or not m["antes"]:
                        it["action"] = "translate"
        revisao.mudar(work, pg, rotulo, fn, autor)
    return pags


# ------------------------------------------------------------------ glossário
def glossario_csv(termos):
    return csv_bytes(("Original", "Tradução"), [(g["term"], g.get("pt") or g.get("translation") or "") for g in termos])


def ler_glossario(nome, b):
    """[{term, pt}] de um CSV (ou tabela do Word). Sem títulos conhecidos, valem as duas primeiras colunas."""
    t = ler_tabela(nome, b); cols = {}
    if t:
        cols = _colunas(t[0], {"term": ("original", "termo", "term", "source"), "pt": ("traducao", "translation", "target", "pt", "pt-br")})
    if len(cols) == 2:
        t = t[1:]
    else:
        cols = {"term": 0, "pt": 1}
    out = {}
    for l in t:
        if len(l) > max(cols.values()) and l[cols["term"]].strip():
            g = {k: " ".join(l[i].split()) for k, i in cols.items()}; out[g["term"].lower()] = g
    if not out:
        raise ValueError("não achei termos no arquivo: use duas colunas, Original e Tradução")
    return list(out.values())
