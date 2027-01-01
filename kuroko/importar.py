"""Importar de uma vez: dos nomes dos arquivos e pastas escolhidos, quais são as obras, os capítulos e os números.

Só olha nomes; nada é aberto aqui. O resultado é uma proposta que a pessoa confere na tela antes de enviar.
"""
import re
from collections import Counter
from pathlib import PurePosixPath

from .documento import EXT

PACOTES = (".cbz", ".zip")
# "Cap. 27", "Chapter 12.5", "c003", "Ep 4", "#8", "chapter-26-1" (26.1) e "第12話"
_MARCA = re.compile(r"(?:(?<![^\W\d_])(?:cap[ií]tulos?|caps?|chapters?|chap|ch|cp|epis[oó]dios?|episodes?|epi?|c(?=\d))|#|第)"
                    r"[\s._\-]*(\d+)(?:[.,](\d+)|[-_](\d)(?!\d))?|(\d+)(?:\.(\d+))?\s*(?:話|话|화|回|章)", re.I)
_VOLUME = re.compile(r"(?<![^\W\d_])(?:volumes?|vols?|tomos?|v(?=\d))[\s._\-]*(\d+)", re.I)
_NUM = re.compile(r"(?<![\w.,])(\d+)(?:[.,](\d+))?(?![^\W_])")
_ENTRE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|【[^】]*】")


def natural(nome):
    """Chave de ordem em que 2 vem antes de 10. Pastas contam: a página 1 da pasta 2 vem depois de toda a pasta 1."""
    return [[(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", p) if t] for p in str(nome).replace("\\", "/").split("/")]


def _numero(inteiro, resto=None):
    return str(int(inteiro)) + (f".{resto}" if resto and int(resto) else "")


def _obra(t):
    """O que sobra do nome sem volume, grupo e pontuação."""
    t = _VOLUME.sub(" ", _ENTRE.sub(" ", t)).replace("_", " ")
    t = re.sub(r"[-.]+", " ", t) if " " not in t.strip() else t
    t = " ".join(t.split()).strip(" -–—.,:;~#|([{")
    return t.title() if t.islower() else t


def _partes(nome):
    """(obra, número, marcado) de um nome só. marcado: o nome diz "capítulo", não é só um número solto."""
    for t in (_ENTRE.sub(" ", nome), nome):
        if m := _MARCA.search(t):
            return _obra(t[:m.start()]), _numero(m[1], m[2] or m[3]) if m[1] else _numero(m[4], m[5]), True
    return None, "", False


def _soltos(nome):
    """Números sem "cap" na frente: [(começo, número)]."""
    t = _VOLUME.sub(lambda m: " " * len(m[0]), _ENTRE.sub(lambda m: " " * len(m[0]), nome)).replace("_", " ")
    return [(m.start(), _numero(m[1], m[2])) for m in _NUM.finditer(t)]


def _ler(nomes):
    """[(obra, número)] de nomes irmãos. Sem "cap", o número é o que muda de um nome para o outro; num nome só, é o último."""
    achados = [_partes(n) for n in nomes]; soltos = {i: _soltos(n) for i, n in enumerate(nomes) if not achados[i][2]}
    comeco = lambda i: _obra(nomes[i][:soltos[i][0][0]]); series, qual = {}, {}; out = []
    for i in (i for i, s in soltos.items() if s):
        series.setdefault(comeco(i), []).append(i)
    for c, ids in series.items():
        larg = min(len(soltos[i]) for i in ids); valores = [len({soltos[i][k][1] for i in ids}) for k in range(larg)]
        qual[c] = valores.index(max(valores)) if max(valores) > 1 else -1
    for i, n in enumerate(nomes):
        obra, num, marcado = achados[i]
        if not marcado:
            s = soltos[i]
            if s:
                ini, num = s[qual[comeco(i)]]; obra = _obra(n[:ini])
            elif v := _VOLUME.search(n):
                num = _numero(v[1]); obra = _obra(n[:v.start()])
            else:
                obra = _obra(n)
        out.append((obra, num))
    return out


def planejar(caminhos):
    """{"obras": [{"nome", "capitulos": [{"numero", "nome", "arquivos": [posições], "paginas"}]}], "ignorados": [nomes]}.
    Um .cbz ou .zip é um capítulo; imagens na mesma pasta são um capítulo. numero "" quando o nome não diz."""
    pacotes, pastas, fora = [], {}, []
    for i, c in enumerate(caminhos):
        p = PurePosixPath(str(c).replace("\\", "/")); ext = p.suffix.lower()
        if p.name.startswith(".") or "__MACOSX" in p.parts or p.name.lower() in ("thumbs.db", "desktop.ini", "comicinfo.xml"):
            continue
        if ext in PACOTES:
            pacotes.append((p.parent, p.stem, [i], None))
        elif ext in EXT:
            pastas.setdefault(p.parent, []).append(i)
        else:
            fora.append(p.name)
    grupos = pacotes + [(d.parent, d.name, sorted(ids, key=lambda i: natural(caminhos[i])), len(ids)) for d, ids in pastas.items()]
    irmaos, obras = {}, {}
    for g in grupos:
        irmaos.setdefault(g[0], []).append(g)
    for mae, gs in irmaos.items():
        for (_, nome, ids, n), (obra, num) in zip(gs, _ler([g[1] for g in gs])):
            sozinho = nome and not num and mae.name == ""       # uma pasta só, com o nome da obra
            if not obra or (not num and not sozinho and mae.name):
                obra = next((o for q in (mae, *mae.parents) if q.name and (o := _obra(q.name))), obra or "")
            obras.setdefault(chave(obra), []).append((obra, {"numero": num, "nome": nome, "arquivos": ids, "paginas": n}))
    out = []
    for cs in obras.values():
        nomes = Counter(o for o, _ in cs); caps = [c for _, c in cs]
        caps.sort(key=lambda c: (not c["numero"], float(c["numero"] or 0), natural(c["nome"])))
        out.append({"nome": nomes.most_common(1)[0][0], "capitulos": caps})
    return {"obras": sorted(out, key=lambda o: o["nome"].lower()), "ignorados": fora}


def chave(nome):
    """Nomes iguais para quem lê: "one_piece" e "One Piece" são a mesma obra."""
    return re.sub(r"[\W_]+", "", nome.lower())
