"""OCR de japonês (texto vertical, furigana, fonte de mangá) com o manga-ocr.
O modelo lê um bloco inteiro de uma vez; não devolve caixas por linha nem confiança,
então a confiança é estimada pela quantidade de caracteres japoneses lidos."""
import re
from PIL import Image
from .lang import ja_chars

_mo = None


def _get():
    global _mo
    if _mo is None:
        from . import modelos                   # antes do manga_ocr: ajusta como os modelos são guardados
        from manga_ocr import MangaOcr
        from .metrics import device
        cpu = device() == "cpu"
        try:
            _mo = MangaOcr(force_cpu=cpu)
        except OSError as e:                    # arquivo que o sistema não abre
            print(f"[modelo] manga-ocr não abriu: {e}", flush=True)
            _mo = MangaOcr(modelos.pasta("kha-white/manga-ocr-base"), force_cpu=cpu)
    return _mo


def normalize(t):
    t = re.sub(r"[．・.…]{2,}", "…", t)
    return t.replace("．", "。").replace("！", "!").replace("？", "?")


def ocr_crop_ja(crop: Image.Image, offset=(0, 0)):
    text = normalize(_get()(crop)) if crop.width > 4 and crop.height > 4 else ""
    n = ja_chars(text)
    conf = 0.9 if n >= 2 else (0.6 if n == 1 or re.search(r"[!?…]", text) else 0.2)
    flags = [] if n else ["sem japonês"]
    x0, y0 = offset
    seg = {"box": [x0, y0, x0 + crop.width, y0 + crop.height], "text": text, "conf": conf}
    return {"text": text, "conf": conf, "flags": flags, "segments": [seg] if text else []}
