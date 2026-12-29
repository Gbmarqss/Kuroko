"""PSD em camadas, com cada fala em texto editável (Photoshop, Photopea).

Camadas de cada arquivo, de baixo para cima:

    Original         a página como veio
    Limpeza          só os remendos onde o texto antigo foi apagado (esconda para ver o original)
    Textos           uma camada de texto por fala, com fonte, tamanho, cor e contorno (efeito Traçado)

O formato é o documentado pela Adobe (Photoshop File Formats Specification). O bloco `EngineData`, que guarda o
texto editável, não está nela: a estrutura segue o que o ag-psd (MIT, © 2016 Agamnentzar) descobriu e publicou.
"""
import json, math, struct, zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from . import desenho, edicao
from .documento import Documento
from .render import FONTS, _riscar, caixinha
from .texto import Fonte

ALTURA_MAX = 30000          # limite do formato PSD


# ------------------------------------------------------------------ bytes
def _u16(t):
    """Texto Unicode do PSD: tamanho + UTF-16."""
    b = (t + "\0").encode("utf-16-be"); return struct.pack(">I", len(b) // 2) + b


def _par(b, n=2):
    return b + b"\0" * (-len(b) % n)


def packbits(a):
    """Compressão RLE do PSD, linha a linha. a = (altura, largura) uint8 -> (tamanho de cada linha, bytes)."""
    H, W = a.shape; v = a.reshape(-1); n = v.size
    novo = np.ones(n, bool); novo[1:] = v[1:] != v[:-1]; novo[::W] = True
    ini = np.flatnonzero(novo); comp = np.diff(np.append(ini, n))
    # repetições de 3 ou mais bytes viram (contagem, byte); o resto é copiado como está. Tudo em pedaços de até 128
    rep = comp >= 3; troca = np.ones(len(ini), bool)
    troca[1:] = rep[1:] | rep[:-1] | (ini[1:] % W == 0)
    gi = ini[troca]; gc = np.diff(np.append(gi, n)); gr = rep[troca]
    k = (gc + 127) // 128; dono = np.repeat(np.arange(len(gi)), k)
    ordem = np.arange(len(dono)) - np.repeat(np.cumsum(k) - k, k)
    ti = gi[dono] + 128 * ordem; tc = np.minimum(128, gc[dono] - 128 * ordem); tr = gr[dono]
    tam = np.where(tr, 2, 1 + tc); pos = np.cumsum(tam) - tam
    out = np.zeros(int(tam.sum()), np.uint8)
    out[pos] = np.where(tr, (257 - tc) % 256, tc - 1)
    out[pos[tr] + 1] = v[ti[tr]]
    li, lc, lp = ti[~tr], tc[~tr], pos[~tr]
    if len(li):
        d = np.arange(int(lc.sum())) - np.repeat(np.cumsum(lc) - lc, lc)
        out[np.repeat(lp + 1, lc) + d] = v[np.repeat(li, lc) + d]
    return np.bincount(ti // W, weights=tam, minlength=H).astype(np.int64), out.tobytes()


# ------------------------------------------------------------------ descritores
class Un(float):
    """Número com unidade: Un(3, '#Pxl')."""

    def __new__(cls, v, un):
        o = float.__new__(cls, v); o.un = un; return o


class Enum(tuple):
    pass


def _chave(k):
    b = k.encode("ascii"); return struct.pack(">I", 0 if len(b) == 4 else len(b)) + b


def _valor(v):
    if isinstance(v, bool):
        return b"bool" + struct.pack(">?", v)
    if isinstance(v, Un):
        return b"UntF" + v.un.encode() + struct.pack(">d", v)
    if isinstance(v, int):
        return b"long" + struct.pack(">i", v)
    if isinstance(v, float):
        return b"doub" + struct.pack(">d", v)
    if isinstance(v, str):
        return b"TEXT" + _u16(v)
    if isinstance(v, bytes):
        return b"tdta" + struct.pack(">I", len(v)) + v
    if isinstance(v, Enum):
        return b"enum" + _chave(v[0]) + _chave(v[1])
    classe, itens = v
    return b"Objc" + _descritor(classe, itens)


def _descritor(classe, itens):
    return _u16("") + _chave(classe) + struct.pack(">I", len(itens)) + b"".join(_chave(k) + _valor(v) for k, v in itens.items())


# ------------------------------------------------------------------ EngineData
def _motor(v, n=0):
    """dict/lista/texto/número -> a notação do motor de texto do Photoshop (parecida com PostScript)."""
    tab = b"\t" * n
    if isinstance(v, dict):
        return b"<<\n" + b"".join(tab + b"\t/" + k.encode() + (b"\n" + tab + b"\t" if isinstance(x, dict) else b" ") + _motor(x, n + 1) + b"\n"
                                  for k, x in v.items()) + tab + b">>"
    if isinstance(v, bool):
        return b"true" if v else b"false"
    if isinstance(v, (list, tuple)):
        if v and isinstance(v[0], dict):
            return b"[\n" + b"".join(tab + _motor(x, n) + b"\n" for x in v) + tab + b"]"
        return b"[ " + b"".join(_motor(x) + b" " for x in v) + b"]"
    if isinstance(v, str):
        b = b"\xfe\xff" + v.encode("utf-16-be")
        return b"(" + b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"
    if isinstance(v, int):
        return str(v).encode()
    t = f"{v:.5f}".rstrip("0"); return (t + "0" if t.endswith(".") else t).encode()


# regras de quebra de linha do japonês: o Photoshop espera encontrá-las mesmo em texto latino
_KINSOKU = [{"Name": f"PhotoshopKinsoku{n}", "NoStart": a, "NoEnd": b, "Keep": "―‥", "Hanging": "、。.,"} for n, a, b in (
    ("Hard", "、。，．・：；？！ー―’”）〕］｝〉》」』】ヽヾゝゞ々ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ゛゜?!)]},.:;℃℉¢％‰", "‘“（〔［｛〈《「『【([{￥＄£＠§〒＃"),
    ("Soft", "、。，．・：；？！’”）〕］｝〉》」』】ヽヾゝゞ々", "‘“（〔［｛〈《「『【"))]
_MOJIKUMI = [{"InternalName": f"Photoshop6MojiKumiSet{n}"} for n in (1, 2, 3, 4)]


_PARAGRAFO = {"Justification": 2, "FirstLineIndent": 0.0, "StartIndent": 0.0, "EndIndent": 0.0, "SpaceBefore": 0.0, "SpaceAfter": 0.0,
              "AutoHyphenate": False, "HyphenatedWordSize": 6, "PreHyphen": 2, "PostHyphen": 2, "ConsecutiveHyphens": 8, "Zone": 36.0,
              "WordSpacing": [0.8, 1.0, 1.33], "LetterSpacing": [0.0, 0.0, 0.0], "GlyphSpacing": [1.0, 1.0, 1.0], "AutoLeading": 1.2,
              "LeadingType": 0, "Hanging": False, "Burasagari": False, "KinsokuOrder": 0, "EveryLineComposer": False}
_AJUSTE = {"Axis": [1.0, 0.0, 1.0], "XY": [0.0, 0.0]}


def _engine(texto, fonte, tam, entrelinha, cor):
    """Texto centralizado com uma fonte só. Cada linha é um parágrafo, como quem aperta Enter."""
    tinta = lambda c: {"Type": 1, "Values": [1.0, *(round(x / 255, 5) for x in c)]}
    preto = tinta((0, 0, 0)); par = {"DefaultStyleSheet": 0, "Properties": _PARAGRAFO}
    estilo = {"Font": 1, "FontSize": float(tam), "FauxBold": False, "FauxItalic": False, "AutoLeading": False, "Leading": float(entrelinha),
              "HorizontalScale": 1.0, "VerticalScale": 1.0, "Tracking": 0, "AutoKerning": True, "Kerning": 0, "BaselineShift": 0.0,
              "FontCaps": 0, "FontBaseline": 0, "Underline": False, "Strikethrough": False, "Ligatures": True, "DLigatures": False,
              "BaselineDirection": 2, "Tsume": 0.0, "StyleRunAlignment": 2, "Language": 0, "NoBreak": False, "FillColor": tinta(cor),
              "StrokeColor": preto, "FillFlag": True, "StrokeFlag": False, "FillFirst": True, "YUnderline": 1, "OutlineWidth": 1.0,
              "CharacterDirection": 0, "HindiNumbers": False, "Kashida": 1, "DiacriticPos": 2}
    linhas = texto.split("\r"); u = lambda t: len(t.encode("utf-16-be")) // 2
    recursos = {
        "KinsokuSet": _KINSOKU, "MojiKumiSet": _MOJIKUMI, "TheNormalStyleSheet": 0, "TheNormalParagraphSheet": 0,
        "ParagraphSheetSet": [{"Name": "Normal RGB", **par}], "StyleSheetSet": [{"Name": "Normal RGB", "StyleSheetData": estilo}],
        "FontSet": [{"Name": n, "Script": 0, "FontType": 0, "Synthetic": 0} for n in ("AdobeInvisFont", fonte)],
        "SuperscriptSize": 0.583, "SuperscriptPosition": 0.333, "SubscriptSize": 0.583, "SubscriptPosition": 0.333, "SmallCapSize": 0.7}
    d = {"EngineDict": {
        "Editor": {"Text": texto + "\r"},
        "ParagraphRun": {"DefaultRunData": {"ParagraphSheet": {"DefaultStyleSheet": 0, "Properties": {}}, "Adjustments": _AJUSTE},
                         "RunArray": [{"ParagraphSheet": par, "Adjustments": _AJUSTE} for _ in linhas],
                         "RunLengthArray": [u(l) + 1 for l in linhas], "IsJoinable": 1},
        "StyleRun": {"DefaultRunData": {"StyleSheet": {"StyleSheetData": {}}}, "RunArray": [{"StyleSheet": {"StyleSheetData": estilo}}],
                     "RunLengthArray": [u(texto) + 1], "IsJoinable": 2},
        "GridInfo": {"GridIsOn": False, "ShowGrid": False, "GridSize": 18.0, "GridLeading": 22.0, "GridColor": preto,
                     "GridLeadingFillColor": preto, "AlignLineHeightToGridFlags": False},
        "AntiAlias": 3, "UseFractionalGlyphWidths": True,
        "Rendered": {"Version": 1, "Shapes": {"WritingDirection": 0, "Children": [{
            "ShapeType": 0, "Procession": 0, "Lines": {"WritingDirection": 0, "Children": []},
            "Cookie": {"Photoshop": {"ShapeType": 0, "PointBase": [0.0, 0.0], "Base": {
                "ShapeType": 0, "TransformPoint0": [1.0, 0.0], "TransformPoint1": [0.0, 1.0], "TransformPoint2": [0.0, 0.0]}}}}]}}},
        "ResourceDict": recursos, "DocumentResources": recursos}
    return b"\n\n" + _motor(d)


@lru_cache(64)
def nome_fonte(arquivo):
    """Nome PostScript, o que o Photoshop usa para achar a fonte instalada."""
    from fontTools.ttLib import TTFont
    with TTFont(FONTS / arquivo, lazy=True) as f:
        return f["name"].getDebugName(6) or Path(arquivo).stem


# ------------------------------------------------------------------ camadas
class Camada:
    """arr = (altura, largura, 3 ou 4) uint8 no canto (x, y)."""

    def __init__(self, nome, arr=None, x=0, y=0, extra=(), visivel=True):
        self.nome, self.x, self.y, self.extra, self.visivel = nome, x, y, list(extra), visivel
        self.arr = np.zeros((0, 0, 4), np.uint8) if arr is None else arr


def _bloco(tipo, dados):
    dados = _par(dados, 4); return b"8BIM" + tipo + struct.pack(">I", len(dados)) + dados


def grupo(nome, camadas):
    """Camadas dentro de uma pasta aberta."""
    sec = lambda t: _bloco(b"lsct", struct.pack(">I", t) + (b"8BIMpass" if t == 1 else b""))
    return [Camada("</Layer group>", extra=[sec(3)]), *camadas, Camada(nome, extra=[sec(1)])]


def _canais(c):
    h, w = c.arr.shape[:2]; out = []
    for ch in range(c.arr.shape[2]):
        if h and w:
            t, b = packbits(np.ascontiguousarray(c.arr[..., ch])); b = struct.pack(">H", 1) + t.astype(">u2").tobytes() + b
        else:
            b = struct.pack(">H", 0)
        out.append((-1 if ch == 3 else ch, b))
    return out[3:] + out[:3]


def gravar(destino, largura, altura, camadas, final):
    """camadas de baixo para cima; final = imagem pronta (o que outros programas mostram como prévia)."""
    if not (0 < largura <= ALTURA_MAX and 0 < altura <= ALTURA_MAX):
        raise ValueError("página grande demais para PSD")
    regs, dados = [], []
    for k, c in enumerate(camadas):
        h, w = c.arr.shape[:2]; canais = _canais(c); nome = c.nome[:120]
        curto = nome.encode("mac_roman", "replace")[:255]; extra = struct.pack(">II", 0, 0) + _par(bytes([len(curto)]) + curto, 4)
        extra += _bloco(b"luni", struct.pack(">I", len(nome.encode("utf-16-be")) // 2) + nome.encode("utf-16-be")) + _bloco(b"lyid", struct.pack(">I", k + 1)) + b"".join(c.extra)
        regs.append(struct.pack(">4iH", c.y, c.x, c.y + h, c.x + w, len(canais)) + b"".join(struct.pack(">hI", i, len(b)) for i, b in canais)
                    + b"8BIMnorm" + bytes([255, 0, 8 if c.visivel else 10, 0]) + struct.pack(">I", len(extra)) + extra)
        dados += [b for _, b in canais]
    info = _par(struct.pack(">h", len(regs)) + b"".join(regs) + b"".join(dados), 4)
    linhas, corpo = zip(*(packbits(np.ascontiguousarray(final[..., ch])) for ch in range(3)))
    dpi = struct.pack(">IHHIHH", 72 << 16, 1, 1, 72 << 16, 1, 1); res = b"8BIM" + struct.pack(">HHI", 1005, 0, len(dpi)) + dpi
    with open(destino, "wb") as f:
        f.write(b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, altura, largura, 8, 3) + struct.pack(">I", 0) + struct.pack(">I", len(res)) + res)
        f.write(struct.pack(">II", len(info) + 8, len(info)) + info + struct.pack(">I", 0))
        f.write(struct.pack(">H", 1) + b"".join(l.astype(">u2").tobytes() for l in linhas) + b"".join(corpo))


# ------------------------------------------------------------------ da página do Kuroko para as camadas
def _rgb(c):
    return ImageColor.getrgb(c)[:3] if isinstance(c, str) else tuple(int(v) for v in c)[:3]


def camada_texto(nome, info, dx=0, dy=0):
    """Uma fala: o desenho dela (o que aparece ao abrir) e o texto editável no mesmo lugar."""
    f = Fonte(FONTS / info["font"], info["size"]); linhas = info["linhas"]; m = info["moldura"]; giro = info.get("giro") or 0; cor = _rgb(info["cor"])
    cx, cy = (m[0] + m[2]) / 2, (m[1] + m[3]) / 2; r = info["rect"]; x0, y0 = r[0] - 2, r[1] - 2
    tela = Image.new("RGB", (r[2] - r[0] + 4, r[3] - r[1] + 4)); _riscar(tela, f, [(t, x - x0, y - y0) for t, x, y in linhas], "white", 0, "white", giro, (cx - x0, cy - y0))
    alfa = np.asarray(tela)[..., 0]; arr = np.empty((*alfa.shape, 4), np.uint8); arr[..., :3] = cor; arr[..., 3] = alfa

    meio = sum(x + f.largura(t) / 2 for t, x, _ in linhas) / len(linhas); base = linhas[0][2] + f.subida
    a = math.radians(giro); s, c = math.sin(a), math.cos(a); px, py = meio - cx, base - cy
    matriz = (c, s, -s, c, cx + px * c - py * s + dx, cy + px * s + py * c + dy)
    ys = [y for _, _, y in linhas]; passo = (ys[-1] - ys[0]) / (len(ys) - 1) if len(ys) > 1 else info["size"] * 1.12
    texto = "\r".join(t for t, _, _ in linhas)
    d = _descritor("TxLr", {"Txt ": texto, "textGridding": Enum(("textGridding", "None")), "Ornt": Enum(("Ornt", "Hrzn")),
                            "AntA": Enum(("Annt", "AnSm")), "TextIndex": 0, "EngineData": _engine(texto, nome_fonte(info["font"]), info["size"], passo, cor)})
    ret = lambda: ("Rctn", {"Top ": Un(0, "#Pnt"), "Left": Un(0, "#Pnt"), "Btom": Un(0, "#Pnt"), "Rght": Un(0, "#Pnt")})
    w = _descritor("warp", {"warpStyle": Enum(("warpStyle", "warpNone")), "warpValue": 0.0, "warpPerspective": 0.0, "warpPerspectiveOther": 0.0,
                            "warpRotate": Enum(("Ornt", "Hrzn")), "bounds": ret(), "uOrder": 0, "vOrder": 0})
    extra = [_bloco(b"TySh", struct.pack(">H6dHI", 1, *matriz, 50, 16) + d + struct.pack(">HI", 1, 16) + w + struct.pack(">4i", 0, 0, 0, 0))]
    if info.get("contorno"):
        R, G, B = (float(v) for v in _rgb(info["cor_contorno"]))
        fx = {"Scl ": Un(100, "#Prc"), "masterFXSwitch": True, "FrFX": ("FrFX", {
            "enab": True, "Styl": Enum(("FStl", "OutF")), "PntT": Enum(("FrFl", "SClr")), "Md  ": Enum(("BlnM", "Nrml")), "Opct": Un(100, "#Prc"),
            "Sz  ": Un(info["contorno"], "#Pxl"), "Clr ": ("RGBC", {"Rd  ": R, "Grn ": G, "Bl  ": B})})}
        extra.append(_bloco(b"lfx2", struct.pack(">II", 0, 16) + _descritor("null", fx)))
    return Camada(nome, arr, x0 + dx, y0 + dy, extra)


def _remendos(original, limpa):
    """Só o que a limpeza mudou, com o resto transparente. None se não mudou nada."""
    a, b = np.asarray(original), np.asarray(limpa); m = (a != b).any(2)
    if not m.any():
        return None
    ly, lx = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0)); y0, y1, x0, x1 = ly[0], ly[-1] + 1, lx[0], lx[-1] + 1
    m = m[y0:y1, x0:x1]; arr = np.zeros((*m.shape, 4), np.uint8); arr[..., :3][m] = b[y0:y1, x0:x1][m]; arr[..., 3][m] = 255
    return arr, int(x0), int(y0)


def _da_folha(pg, original, limpa, textos, dx, dy, varias):
    """(camada de limpeza ou None, camadas de texto) de uma página, deslocadas para o lugar dela no arquivo."""
    r = _remendos(original, limpa); limpeza = Camada(f"Limpeza {pg}" if varias else "Limpeza", r[0], r[1] + dx, r[2] + dy) if r else None; cs = []
    for it, info in textos:
        if not info.get("linhas"):
            continue
        nome = f"{pg + ' · ' if varias else ''}{edicao.rotulo(it['id'])} · {' '.join(info['used'].split())[:40]}"
        if info.get("caixa"):          # legenda discreta: a caixinha branca é uma camada comum embaixo do texto
            q = info["rect"]; im = Image.new("RGBA", (q[2] - q[0] + 1, q[3] - q[1] + 1), (255, 255, 255, 0))
            caixinha(ImageDraw.Draw(im), [0, 0, q[2] - q[0], q[3] - q[1]], info["size"])
            cs.append(Camada(f"{nome} (fundo)", np.asarray(im), q[0] + dx, q[1] + dy))
        cs.append(camada_texto(nome, info, dx, dy))
    return limpeza, cs


def grupos(doc: Documento):
    """Quais páginas vão em cada arquivo: uma por arquivo no mangá; na tira, as seguidas até o limite de altura."""
    if doc.tipo != "tira":
        return [[f.nome] for f in doc.folhas]
    out, alto = [], 0
    for f in doc.folhas:
        if not out or alto + f.altura > ALTURA_MAX:
            out.append([]); alto = 0
        out[-1].append(f.nome); alto += f.altura
    return out


def montar(cap: Path, doc: Documento, pags, bible, destino: Path):
    """Grava um PSD com uma ou mais páginas (seguidas) do capítulo. Devolve as fontes usadas."""
    folhas = [doc.folha(p) for p in pags]; W = max(f.largura for f in folhas); H = sum(f.altura for f in folhas); varias = len(pags) > 1
    fundo, final = np.full((H, W, 3), 255, np.uint8), np.full((H, W, 3), 255, np.uint8); limpezas, textos, fontes, y = [], [], set(), 0
    for f in folhas:
        x = (W - f.largura) // 2; original, limpa, pronta, colocados = desenho.em_camadas(cap, f.nome, bible)
        fundo[y:y + f.altura, x:x + f.largura] = original; final[y:y + f.altura, x:x + f.largura] = pronta
        l, t = _da_folha(f.nome, original, limpa, colocados, x, y, varias); y += f.altura
        limpezas += [l] if l else []; textos += t; fontes |= {i["font"] for _, i in colocados if i.get("linhas")}
    if varias and limpezas:
        limpezas = grupo("Limpeza", limpezas)
    gravar(destino, W, H, [Camada("Original", fundo), *limpezas, *(grupo("Textos", textos) if textos else [])], final)
    return sorted(fontes)


LEIA = """Kuroko: páginas em PSD

1. Instale as fontes da pasta "fontes" antes de abrir os arquivos (clique com o botão direito, Instalar).
2. Abra os .psd no Photoshop ou no Photopea (photopea.com). Cada fala é uma camada de texto editável.

Camadas: Textos (editáveis, contorno no efeito Traçado), Limpeza (remendos; esconda para ver o original) e Original.
Na tira contínua, as páginas seguidas vão juntas em arquivos de até 30.000 px de altura, o limite do formato.
O que for mudado no PSD não volta para o Kuroko.
"""


def empacotar(pasta: Path, fontes, destino: Path):
    """Junta os PSDs da pasta, as fontes usadas (com as licenças) e as instruções num .zip."""
    tmp = destino.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(pasta.glob("*.psd")):
            z.write(p, p.name)
        for n in sorted(fontes):
            z.write(FONTS / n, f"fontes/{n}")
        for p in [FONTS / "FONTES.md", *sorted((FONTS / "licencas").glob("*"))]:
            z.write(p, f"fontes/{'licencas/' if p.parent != FONTS else ''}{p.name}")
        z.writestr("LEIA-ME.txt", LEIA)
    tmp.replace(destino)
