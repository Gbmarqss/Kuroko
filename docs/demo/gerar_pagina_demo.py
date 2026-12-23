"""Gera uma página de quadrinho 100% sintética (desenho e texto feitos aqui) para demonstrar o Kuroko
sem usar nenhuma obra de terceiros.

    python docs/demo/gerar_pagina_demo.py docs/demo/paginas/cap1
"""
import math, random, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parents[2] / "kuroko" / "fonts"
W, H = 1200, 1700
random.seed(7)


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def bubble(d, box, lines, size=34, tail=None):
    x0, y0, x1, y1 = box
    d.ellipse(box, fill="white", outline="black", width=5)
    if tail:   # rabicho por cima do contorno, depois o miolo do balão esconde a base dele
        cx = (x0 + x1) // 2
        d.polygon([(cx - 30, y1 - 30), (cx + 30, y1 - 30), tail], fill="white", outline="black", width=5)
        d.ellipse((x0 + 5, y0 + 5, x1 - 5, y1 - 5), fill="white")
    f = font("ComicNeue-Bold.ttf", size); lh = int(size * 1.15)
    ty = (y0 + y1) // 2 - lh * len(lines) // 2
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=f)
        d.text(((x0 + x1) / 2 - w / 2, ty + i * lh), ln, font=f, fill="black")


def speed_lines(d, box, cx, cy, n=70):
    x0, y0, x1, y1 = box
    for _ in range(n):
        a = random.uniform(0, 2 * math.pi); r0 = random.uniform(260, 420)
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + 900 * math.cos(a), cy + 900 * math.sin(a))],
               fill="black", width=random.choice([1, 2, 3]))


def person(d, cx, cy, s=1.0, hair="black"):
    r = int(70 * s)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="white", outline="black", width=4)              # rosto
    d.chord((cx - r - 6, cy - r - 10, cx + r + 6, cy + r // 2), 180, 360, fill=hair)                  # cabelo
    d.ellipse((cx - 30 * s, cy - 5, cx - 14 * s, cy + 15), fill="black")                             # olhos
    d.ellipse((cx + 14 * s, cy - 5, cx + 30 * s, cy + 15), fill="black")
    d.arc((cx - 22 * s, cy + 20, cx + 22 * s, cy + 45), 20, 160, fill="black", width=3)              # boca
    d.rectangle((cx - 55 * s, cy + r, cx + 55 * s, cy + r + 170 * s), fill="white", outline="black", width=4)  # corpo


class Panel:
    """Desenha num quadro separado e cola na página: nada vaza para fora da moldura."""
    def __init__(self, page, box):
        self.page, self.box = page, box
        self.img = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), "white")
        self.d = ImageDraw.Draw(self.img)

    def __enter__(self):
        ox, oy = self.box[:2]; d = self.d
        class Shift:   # mesma API do ImageDraw, em coordenadas da página
            def __getattr__(_, name):
                fn = getattr(d, name)
                def call(xy, *a, **k):
                    return fn(_shift(xy, ox, oy), *a, **k)
                return call if name in ("ellipse", "rectangle", "line", "polygon", "chord", "arc", "text") else fn
        return Shift()

    def __exit__(self, *_):
        self.page.paste(self.img, self.box[:2])
        ImageDraw.Draw(self.page).rectangle(self.box, outline="black", width=6)


def _shift(xy, ox, oy):
    if isinstance(xy, (list, tuple)) and xy and isinstance(xy[0], (list, tuple)):
        return [(x - ox, y - oy) for x, y in xy]
    if len(xy) == 4:
        return (xy[0] - ox, xy[1] - oy, xy[2] - ox, xy[3] - oy)
    return (xy[0] - ox, xy[1] - oy)


def main(dest):
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (W, H), "white")
    p1, p2, p3 = (40, 40, 1160, 620), (40, 650, 590, 1660), (620, 650, 1160, 1660)

    # quadro 1: dois personagens conversando
    with Panel(img, p1) as d:
      for x in range(60, 1150, 18):                      # retícula simples no fundo
        for y in range(420, 610, 18):
            d.ellipse((x, y, x + 5, y + 5), fill=(90, 90, 90))
      person(d, 330, 400, 1.1); person(d, 860, 410, 1.0, hair=(70, 70, 70))
      bubble(d, (80, 70, 470, 270), ["HEY! WAIT FOR", "ME, KENJI!"], tail=(300, 315))
      bubble(d, (690, 80, 1130, 290), ["YOU'RE LATE", "AGAIN. THE TRAIN", "LEAVES NOW!"], size=32, tail=(840, 330))

    # quadro 2: susto, com texto vertical
    with Panel(img, p2) as d:
      person(d, 360, 1250, 1.2)
      bubble(d, (90, 700, 540, 930), ["W-WAIT... I", "FORGOT MY", "TICKET!"], size=36, tail=(330, 1110))
      d.ellipse((90, 1010, 190, 1420), fill="white", outline="black", width=5)
      f = font("ComicNeue-Bold.ttf", 46)
      for i, ch in enumerate("AAH!"):
          w = d.textlength(ch, font=f); d.text((140 - w / 2, 1080 + i * 62), ch, font=f, fill="black")

    # quadro 3: efeito sonoro + narração
    with Panel(img, p3) as d:
      speed_lines(d, p3, 890, 1250)
      d.rectangle((640, 670, 1140, 790), fill="white", outline="black", width=4)
      f = font("ComicNeue-Bold.ttf", 30)
      d.text((660, 690), "MEANWHILE, AT THE", font=f, fill="black"); d.text((660, 735), "STATION...", font=f, fill="black")
      sfx = font("Bangers-Regular.ttf", 120)
      d.text((700, 1380), "WHOOSH!", font=sfx, fill="white", stroke_width=8, stroke_fill="black")
    img.save(dest / "001.png")
    print("ok:", dest / "001.png")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/demo/paginas/cap1")
