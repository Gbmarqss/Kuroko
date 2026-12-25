"""Idiomas do capítulo, lidos a cada chamada (o --lang/--to da linha de comando vale mesmo depois dos imports).

MANGA_SRC_LANG  idioma de origem: en (padrão) | ja | ko | pt | es | fr | it | de
MANGA_DST_LANG  idioma de destino: pt-br (padrão) | en | es | fr | it | de
"""
import os, re

JA_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f\u30fc]")
HANGUL_RE = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
# letras latinas com acento (para OCR e checagens em português, espanhol, francês...)
LAT = "A-Za-zÀ-ÖØ-öø-ÿ"

NOMES = {"en": "inglês", "ja": "japonês", "ko": "coreano", "pt": "português do Brasil", "pt-br": "português do Brasil",
         "es": "espanhol", "fr": "francês", "it": "italiano", "de": "alemão"}
ROTULO = {"pt-br": "PT-BR", "pt": "PT-BR", "en": "EN", "es": "ES", "fr": "FR", "it": "IT", "de": "DE"}
ISO = {"pt-br": "pt-BR", "pt": "pt-BR", "en": "en", "es": "es", "fr": "fr", "it": "it", "de": "de"}
SRC_LANGS = ["en", "ja", "ko", "pt", "es", "fr", "it", "de"]
DST_LANGS = ["pt-br", "en", "es", "fr", "it", "de"]


def src():
    return os.environ.get("MANGA_SRC_LANG", "en").lower()


def dst():
    d = os.environ.get("MANGA_DST_LANG", "pt-br").lower()
    return "pt-br" if d == "pt" else d


def is_ja():
    return src() == "ja"


def is_ko():
    return src() == "ko"


def sem_latim():
    """Origem que não usa letras latinas: tem OCR próprio e não passa pelo dicionário de palavras."""
    return src() in ("ja", "ko")


def base(lang):
    """Código do wordfreq/OCR: pt-br -> pt."""
    return lang.split("-")[0]


def classic():
    """Par original do projeto (EN -> PT-BR), com dicionário de SFX e regras próprias."""
    return src() == "en" and dst() == "pt-br"


def dst_label():
    return ROTULO.get(dst(), dst().upper())


def dst_iso():
    return ISO.get(dst(), dst())


def ja_chars(text):
    return len(JA_RE.findall(text or ""))


def asiaticos(text):
    """Letras japonesas, chinesas ou coreanas no texto."""
    return ja_chars(text) + len(HANGUL_RE.findall(text or ""))


def caixa_alta():
    """Tradução em MAIÚSCULAS (padrão das edições BR de mangá). MANGA_CAIXA=normal desliga."""
    return os.environ.get("MANGA_CAIXA", "alta") != "normal"


def rtl():
    """Ordem de leitura. Padrão: mangá (direita -> esquerda) se a origem é japonês ou inglês de mangá;
    quadrinho ocidental/brasileiro (esquerda -> direita) nos outros idiomas. MANGA_LEITURA=rtl|ltr."""
    v = os.environ.get("MANGA_LEITURA", "").lower()
    if v in ("rtl", "ltr"):
        return v == "rtl"
    return src() in ("ja", "en")
