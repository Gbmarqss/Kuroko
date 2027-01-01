"""Quebra de linha do letreiramento: onde um texto pode ser partido e qual divisão fica mais equilibrada no balão.

Uma quebra escrita pela pessoa (Enter) é sempre respeitada. Separar sílabas é o último recurso, e só nos idiomas em que
a regra cabe aqui (português e espanhol); nos outros a palavra só parte onde já tem hífen ou reticências.
"""
import re

from .lang import dst

VOGAIS = "aeiouáàâãéêíóôõúüï"
JUNTAS = {a + b for a in "bcdfgptv" for b in "lr"} | {"ch", "lh", "nh"}        # pares que não se separam
LETRAS = re.compile(r"[^\W\d_]+")
NATURAL = re.compile(r"(?<=[^\W\d_]{3}-)(?=[^\W\d_]{2})|(?<=[^\W\d_]\.\.\.)(?=[^\W\d_]{2})|(?<=[^\W\d_]…)(?=[^\W\d_]{2})")
CUSTO_HIFEN, CUSTO_SOLTA, BONUS_PONTO = .85, .1, .05
CUSTO_TRACO, CUSTO_TRATAMENTO = .08, .3          # partir num hífen que já existe; separar o nome do -san
TRATAMENTO = re.compile(r"^(?:san|kun|chan|sama|senpai|sensei|dono|nim|ssi)\b", re.I)
# ligam na palavra seguinte: melhor descerem junto com ela
SOLTAS = set("a o e as os um uma de da do das dos em no na nos nas ao à por que se meu minha seu sua el la los las un una y en con the an of to in on my your and".split())


def silabas(palavra, lang=None):
    """Posições onde a palavra pode ser separada com hífen. Encontro de vogais nunca é separado (di-tongo ou hi-ato: na
    dúvida, não parte), nem sobra uma letra sozinha."""
    lang = lang or dst(); p = palavra.lower()
    if lang not in ("pt-br", "es"):
        return []
    juntas = JUNTAS | ({"ll", "rr"} if lang == "es" else set()); out = []
    for m in re.finditer(rf"(?<=[{VOGAIS}])[^{VOGAIS}]+(?=[{VOGAIS}])", p):
        g = m.group(); k = m.end() - (2 if g[-2:] in juntas else 1)
        if p[:4] in ("subl", "subr") and k <= 3:           # sub-locar, mas su-blime: não arrisca
            continue
        if k >= 2 and len(p) - k >= 2:
            out.append(k)
    return out


def pedacos(texto, hifen=False, exato=False):
    """[(pedaço, o que vem depois)]: " " espaço, "-" hífen se a linha acabar ali, "" nada, "\\n" quebra da pessoa.
    exato: só quebra onde a pessoa quebrou."""
    out = []
    for linha in texto.split("\n"):
        palavras = [" ".join(linha.split())] if exato else linha.split()
        for w in palavras:
            if not w:
                continue
            cortes = {} if exato else {m.start(): "" for m in NATURAL.finditer(w)}
            for m in LETRAS.finditer(w) if hifen and not exato else ():
                cortes.update({m.start() + k: "-" for k in silabas(m.group())})
            i = 0
            for k in sorted(cortes):
                out.append((w[i:k], cortes[k])); i = k
            out.append((w[i:], " "))
        if out:
            out[-1] = (out[-1][0], "\n")
    return out


def juntar(ped, i, j):
    """A linha formada pelos pedaços i..j-1."""
    return "".join(t + (" " if s == " " else "") for t, s in ped[i:j - 1]) + ped[j - 1][0] + ("-" if ped[j - 1][1] == "-" else "")


def _ate(ped, i, font, larg):
    """Os fins de linha possíveis para a linha que começa em i: [(j, texto, largura)]."""
    out = []
    for j in range(i + 1, len(ped) + 1):
        t = juntar(ped, i, j); w = font.largura(t)
        if t.endswith("-") and i and ped[j - 1][1] == ped[i - 1][1] == "-" and " " not in t:
            continue                                # um hífen por palavra: "pre-pa-rada" não se lê
        if w <= larg:
            out.append((j, t, w))
        elif font.largura(t.removesuffix("-")) > larg:
            break
        if ped[j - 1][1] == "\n":
            break
    return out


def encher(ped, font, larguras):
    """Enche cada linha até onde der. Linhas, ou None se não couber nas larguras dadas."""
    i, linhas = 0, []
    for larg in larguras:
        if i == len(ped):
            break
        op = _ate(ped, i, font, larg)
        if not op:
            return None
        i = op[-1][0]; linhas.append(op[-1][1])
    return linhas if i == len(ped) else None


def custo_fim(linha, sep, ultima, prox=""):
    """Quanto custa acabar uma linha aqui."""
    if ultima or sep == "\n":
        return 0.0
    if sep == "-":
        return CUSTO_HIFEN
    if sep == "":
        return CUSTO_TRACO if not TRATAMENTO.match(prox) else CUSTO_TRATAMENTO
    fim = linha.split()[-1].lower()
    return CUSTO_SOLTA if fim in SOLTAS else -BONUS_PONTO if fim[-1] in ".,!?…;:" else 0.0


def equilibrar(ped, font, larguras, com_fins=False):
    """A melhor divisão em exatamente len(larguras) linhas: linhas parecidas em relação ao espaço de cada uma, poucos
    hífens e sem palavrinha pendurada no fim da linha. None se não houver. com_fins: devolve também [(como acaba, o que vem depois)]."""
    est = {0: (0, [], [])}             # pedaços já usados -> (custo, linhas, fins)
    for larg in larguras:
        prox = {}
        for i, (c, ls, fs) in est.items():
            for j, t, w in _ate(ped, i, font, larg) if i < len(ped) else ():
                fim = (ped[j - 1][1], ped[j][0] if j < len(ped) else "")
                n = c + (w / max(1, larg)) ** 2 + custo_fim(t, fim[0], j == len(ped), fim[1])
                if j not in prox or n < prox[j][0]:
                    prox[j] = (n, ls + [t], fs + [fim])
        est = prox
    if len(ped) not in est:
        return None
    return est[len(ped)][1:] if com_fins else est[len(ped)][1]


def quebrar(texto, font, larg, hifen=False):
    """Linhas de um texto numa largura fixa. Palavra maior que a largura fica inteira, passando dela."""
    ped = pedacos(texto, hifen); i, n = 0, 0
    while i < len(ped):
        op = _ate(ped, i, font, larg); i = op[-1][0] if op else i + 1; n += 1
    linhas = equilibrar(ped, font, [larg] * n)
    if linhas is None:                 # tem palavra que não cabe
        linhas, i = [], 0
        while i < len(ped):
            op = _ate(ped, i, font, larg); j = op[-1][0] if op else i + 1; linhas.append(juntar(ped, i, j)); i = j
    return linhas
