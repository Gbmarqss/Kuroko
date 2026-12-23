"""Monta a imagem do README: original | o que o Kuroko detectou | tradução.

    python docs/demo/montar_comparativo.py <input/001.png> <work/001.json> <output/001.png> docs/img/exemplos/demo.png
"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONTE = str(Path(__file__).resolve().parents[2] / "kuroko" / "fonts" / "BarlowCondensed-SemiBold.ttf")
COR = {"text_bubble": (30, 120, 230), "text_free": (240, 120, 0), "bubble": (40, 170, 80)}
NOME = {"text_bubble": "fala", "text_free": "texto livre / SFX"}


def deteccao(img, data):
    im = img.copy(); d = ImageDraw.Draw(im, "RGBA"); f = ImageFont.truetype(FONTE, 30)
    for it in data["items"]:
        c = COR[it["kind"]]
        if it.get("bubble"):
            d.rectangle(it["bubble"], outline=COR["bubble"] + (255,), width=4)
        d.rectangle(it["box"], fill=c + (45,), outline=c + (255,), width=5)
        lab = f'#{it["id"]} {NOME[it["kind"]]}'
        x, y = it["box"][0], max(0, it["box"][1] - 32)
        d.text((x, y), lab, font=f, fill=c + (255,), stroke_width=4, stroke_fill="white")
    return im


def main(src, js, out, dest):
    a = Image.open(src).convert("RGB"); c = Image.open(out).convert("RGB")
    b = deteccao(a, json.loads(open(js).read()))
    gap, top = 40, 110
    W = a.width * 3 + gap * 4; H = a.height + top + gap
    s = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(s); f = ImageFont.truetype(FONTE, 60)
    for k, (im, t) in enumerate([(a, "1. Original (EN)"), (b, "2. Detecção + OCR"), (c, "3. Kuroko (PT-BR)")]):
        x = gap + k * (a.width + gap)
        s.paste(im, (x, top)); d.text((x, 30), t, font=f, fill="black")
        d.rectangle((x - 2, top - 2, x + a.width + 2, top + a.height + 2), outline=(180, 180, 180), width=2)
    s.thumbnail((2400, 2400))
    s.save(dest, optimize=True)
    print("ok:", dest, s.size)


if __name__ == "__main__":
    main(*sys.argv[1:5])
