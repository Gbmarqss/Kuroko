"""Idioma de origem do capítulo: MANGA_SRC_LANG = en (padrão) | ja. Lido a cada chamada,
para o --lang da linha de comando valer mesmo depois dos imports."""
import os, re

JA_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f\u30fc]")


def src():
    return os.environ.get("MANGA_SRC_LANG", "en").lower()


def is_ja():
    return src() == "ja"


def ja_chars(text):
    return len(JA_RE.findall(text or ""))


def caixa_alta():
    """Tradução em MAIÚSCULAS (padrão das edições BR de mangá). MANGA_CAIXA=normal desliga."""
    return os.environ.get("MANGA_CAIXA", "alta") != "normal"
