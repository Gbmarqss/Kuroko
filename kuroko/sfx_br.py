"""Política de SFX (onomatopeias) em PT-BR — sem tradução ao pé da letra.

Em inglês há dois tipos de SFX, e cada um pede um tratamento:
  * SOM ("WHOOSH", "BONK", "SLAM"): não se traduz o significado, se adapta o SOM ao que o leitor
    brasileiro de mangá reconhece ("VUUSH", "POF", "BAM"). Traduzir o sentido ("SLAM" -> "BATIDA")
    soa estranho; manter em inglês também funciona, porque muitos já são usados aqui ("CRASH", "BANG").
  * DESCRITIVO ("CLASP", "STARE", "LOOM"): não é som, descreve a ação (estilo das edições em inglês
    para SFX japonês sem equivalente). Aqui vale um verbo curto no presente ("AGARRA", "ENCARA").

O dicionário garante a mesma escolha em todos os capítulos, sem gastar IA. O que não está nele fica
com a IA, que recebe a mesma regra no prompt.

MANGA_SFX_MODO:
  adaptar (padrão)  som -> equivalente BR; descritivo -> verbo curto
  som               só adapta som; descritivo fica em inglês
  manter            não traduz nenhum SFX (fica como no original)
"""
import os, re

SOM = {
    # golpes e impactos
    "BONK": "POF", "BOP": "POF", "THWACK": "PÁ", "WHACK": "PÁ", "SMACK": "PLAFT", "SLAP": "PLAFT", "THWAP": "PÁ",
    "WHAM": "BAM", "BAM": "BAM", "SLAM": "BAM", "POW": "POW", "PUNCH": "POW", "KAPOW": "KAPOW", "BASH": "PÁ",
    "THUD": "TUM", "THUMP": "TUM", "THONK": "TONC", "CLONK": "CLONC", "CRUNCH": "CRAC", "CRACK": "CRAC",
    "CRASH": "CRASH", "SMASH": "CRASH", "BANG": "BANG", "BOOM": "BUM", "KABOOM": "KABUM", "BLAM": "BLAM",
    "STAB": "TCHAC", "SLASH": "TCHAC", "SHING": "SHING", "CLANG": "CLANG", "CLANK": "CLANC",
    # movimento
    "WHOOSH": "VUUSH", "SWOOSH": "VUUSH", "SWISH": "FUUSH", "FWIP": "VUPT", "FWOOSH": "FUUSH", "WHIP": "VUPT",
    "ZOOM": "ZUUM", "ZIP": "ZIP", "VROOM": "VRUUM", "WHIRR": "VRRR", "WHIR": "VRRR",
    "TAP": "TEC", "STEP": "TEC", "STOMP": "TUM", "SHUFFLE": "FRUSH", "RUSTLE": "FRUSH", "FLUTTER": "FLAP",
    "FLAP": "FLAP", "THROW": "VUPT",
    # objetos e aparelhos
    "CLICK": "CLIC", "CLACK": "CLAC", "CLATTER": "CLAC", "KNOCK": "TOC", "DING": "DING", "DONG": "DONG",
    "RING": "TRIM", "BEEP": "BIP", "BUZZ": "BZZZ", "BZZT": "BZZT", "CREAK": "NHEEC", "SQUEAK": "NHIC",
    "POP": "POP", "PLOP": "PLOFT", "SPLASH": "SPLASH", "SPLAT": "SPLAT", "DRIP": "PING",
    "THUNK": "TUNC", "SLIDE": "SHHH", "RIP": "RASGA", "TEAR": "RASGA", "CHING": "TCHIM", "JINGLE": "TLIM",
    # corpo e voz. Estes quatro não são som, mas em verbo confundem ("FORMIGA"): valem sempre, também em balão
    "TINGLE": "ARREPIO", "PRICKLE": "ARREPIO", "WHISPER": "SUSSURRO", "MUTTER": "MURMÚRIO",
    "GULP": "GLUP", "SNIFF": "SNIF", "SOB": "BUÁ", "SNORE": "ZZZ", "COUGH": "COF", "ACHOO": "ATCHIM",
    "GROWL": "GRRR", "GRR": "GRRR", "GRRR": "GRRR", "HMPH": "HMPF", "PANT": "ARF", "HUFF": "ARF",
    "BADUMP": "TUM-TUM", "BA-DUMP": "TUM-TUM", "THROB": "TUM-TUM", "RUMBLE": "RRRUM", "GROAN": "UNGH",
}

DESCRITIVO = {
    "CLASP": "AGARRA", "GRAB": "AGARRA", "GRIP": "APERTA", "SQUEEZE": "APERTA", "CLENCH": "CERRA",
    "STARE": "ENCARA", "GLARE": "ENCARA", "GLANCE": "OLHA", "PEEK": "ESPIA", "LOOK": "OLHA",
    "MENACE": "TENSÃO", "SLUMP": "DESABA", "KNEEL": "AJOELHA",
    "LOOM": "SURGE", "APPEAR": "SURGE", "SHIVER": "TREME", "SHUDDER": "TREME", "TREMBLE": "TREME",
    "FLINCH": "ESTREMECE", "JOLT": "ESTREMECE", "NOD": "ASSENTE", "SMILE": "SORRI", "GRIN": "SORRI",
    "SMIRK": "SORRI", "BLUSH": "CORA", "SIGH": "SUSPIRA", "GASP": "ARFA", "TURN": "VIRA", "SPIN": "GIRA",
    "PULL": "PUXA", "PUSH": "EMPURRA", "TUG": "PUXA", "HUG": "ABRAÇA", "POINT": "APONTA", "RUSH": "DISPARA",
    "SHOCK": "CHOQUE", "SILENCE": "SILÊNCIO", "STAND": "LEVANTA", "SIT": "SENTA", "FALL": "CAI",
    "DROP": "CAI", "SWAY": "BALANÇA", "WOBBLE": "BALANÇA", "FIDGET": "INQUIETA", "NUDGE": "CUTUCA",
    "POKE": "CUTUCA", "PAT": "AFAGA", "BOW": "CURVA-SE", "WAVE": "ACENA", "SNATCH": "ARRANCA",
    "DASH": "DISPARA",
}

PROMPT_REGRA = """SFX (onomatopeias) NÃO se traduzem ao pé da letra:
- SFX de SOM: adapte o som ao padrão de mangá BR, não o significado ("WHOOSH"->"VUUSH", "BONK"->"POF",
  "SLAM"->"BAM", "THUD"->"TUM", "CLICK"->"CLIC"). Muitos ficam iguais ("CRASH", "BANG", "SPLASH", "POW").
- SFX DESCRITIVO (descreve ação, não é som: "CLASP", "STARE", "LOOM", "JOLT"): verbo ou substantivo
  curto que combine com a CENA ("AGARRA", "ENCARA", "SURGE"; "JOLT" do trem = "SOLAVANCO", de uma
  pessoa = "ESTREMECE"). Nunca uma frase.
- Repita o padrão do original (alongamentos "WHOOOSH"->"VUUUUSH", repetições "BONK BONK"->"POF POF")."""


def modo():
    return os.environ.get("MANGA_SFX_MODO", "adaptar")


def _forms(w):
    """Formas para procurar no dicionário: palavra crua e com letras alongadas reduzidas."""
    k = re.sub(r"[^A-Z\-]", "", w.upper())
    yield k
    yield re.sub(r"(.)\1{2,}", r"\1\1", k)
    yield re.sub(r"(.)\1+", r"\1", k)


def _lookup(w):
    for f in _forms(w):
        if f in SOM:
            return SOM[f], "som"
        if f in DESCRITIVO:
            return DESCRITIVO[f], "descritivo"
    return None, None


def _stretch(orig, pt):
    """Mantém o alongamento: WHOOOOSH (4 'O') -> VUUUUSH."""
    m = re.search(r"([A-Z])\1{2,}", orig.upper())
    if not m:
        return pt
    v = re.search(r"([AEIOUÁÉÍÓÚ])\1*", pt)
    if not v or len(m.group(0)) <= len(v.group(0)):
        return pt
    return pt[:v.start()] + v.group(1) * len(m.group(0)) + pt[v.end():]


def classify(text):
    """'som' / 'descritivo' se TODAS as palavras são SFX do dicionário, senão None."""
    words = [w for w in re.split(r"[\s,]+", text.strip()) if re.search(r"[A-Za-z]", w)]
    if not words or len(words) > 6:
        return None, None
    tipos, out = set(), []
    for w in words:
        pt, tipo = _lookup(w)
        if not pt:
            return None, None
        tipos.add(tipo)
        punct = re.sub(r"[A-Za-z\-']", "", w)
        out.append(_stretch(w, pt) + punct)
    return ("descritivo" if tipos == {"descritivo"} else "som"), " ".join(out)


def apply(item, r):
    """Aplica a política num item já respondido pela IA. Devolve 'dicionario', 'mantido', 'ia' ou None (não é SFX)."""
    if r.get("action") != "translate":
        return None
    src = r.get("ocr_fixed") or item.get("ocr", "")
    tipo, pt = classify(src)
    if tipo == "descritivo" and item.get("kind") == "text_bubble":
        tipo = None          # "LOOK!" num balão é fala, não SFX
    if not tipo:
        return "ia" if item.get("sfx_pass") else None
    m = modo()
    ia_txt = (r.get("translation") or "").strip()
    if m == "manter" or (m == "som" and tipo == "descritivo"):
        r["action"] = "keep"; r["note"] = (r.get("note", "") + f" | SFX {tipo} mantido (MANGA_SFX_MODO={m})").strip(" |")
        return "mantido"
    if tipo == "descritivo":
        # descritivo depende da cena: vale a escolha da IA, a não ser que ela tenha falhado
        ruim = not ia_txt or _norm(ia_txt) == _norm(src) or len(ia_txt.split()) > 2
        if not ruim:
            return "ia"
    # mantém a pontuação que a IA colocou ("BAM!" e não "BAM")
    tail = re.search(r"[!?.…~]+$", ia_txt)
    if tail and not re.search(r"[!?.…~]$", pt):
        pt += tail.group(0)
    if _norm(ia_txt) != _norm(pt):
        r["note"] = (r.get("note", "") + f" | SFX {tipo}: dicionário ({ia_txt} -> {pt})").strip(" |")
    r["translation"] = r["short"] = pt
    return "dicionario"


def _norm(t):
    return re.sub(r"[^A-ZÁÉÍÓÚÂÊÔÃÕÇ]", "", t.upper())
