"""Gera o ícone do programa (kuroko/web/icone.ico) a partir da arte da marca. Rode depois de trocar a arte.

Encolher a arte inteira para 16 pixels vira um borrão. Então cada tamanho tem o seu desenho: até 28 px (barra de
título), a personagem simplificada em formas; até 48 px (barra de tarefas), só a cabeça; daí para cima, a arte toda.
"""
from pathlib import Path
from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parents[1]
ARTE = Image.open(RAIZ / "docs" / "img" / "marca" / "icone.png").convert("RGB")
TAMANHOS = (16, 20, 24, 28, 32, 40, 48, 64, 96, 128, 256)
CLARO, PRETO, VERDE = (243, 241, 236), (14, 14, 16), (20, 184, 166)


def simples(n):
    """Desenhada numa grade de 16: os detalhes caem em pixels inteiros no menor tamanho."""
    u = 32; g = Image.new("RGB", (16 * u, 16 * u), CLARO); d = ImageDraw.Draw(g); q = lambda *v: tuple(x * u for x in v)
    d.ellipse(q(1.5, 1, 14.5, 13), fill=PRETO); d.polygon(q(1.5, 7, 14.5, 7, 15, 14, 12, 15, 4, 15, 1, 14), fill=PRETO)      # cabelo
    d.rounded_rectangle(q(4, 6, 12, 13), 2.6 * u, fill=CLARO)                                                             # rosto
    d.polygon(q(3.5, 5, 12.5, 5, 12.5, 7.6, 11, 6.6, 9.6, 8, 8, 6.8, 6.4, 8, 5, 6.8, 3.5, 8.4), fill=PRETO)                   # franja
    d.rectangle(q(5, 9, 6.99, 10.99), fill=PRETO); d.rectangle(q(9, 9, 10.99, 10.99), fill=PRETO)                            # olhos
    d.rectangle(q(3, 4, 6.99, 4.99), fill=VERDE)                                                                          # presilha
    return g


def desenhar(n):
    g = simples(n) if n <= 28 else ARTE.crop((46, 26, 446, 426) if n <= 48 else (14, 14, 498, 498))      # a arte tem uma borda branca fora do quadro
    lado = max(n * 4, 512); g = g.resize((lado, lado), Image.LANCZOS)
    m = Image.new("L", g.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, lado - 1, lado - 1), lado * .2, fill=255)
    g.putalpha(m)
    return g.resize((n, n), Image.BOX if n <= 28 else Image.LANCZOS)


if __name__ == "__main__":
    ims = [desenhar(n) for n in TAMANHOS]
    ims[-1].save(RAIZ / "kuroko" / "web" / "icone.ico", sizes=[(n, n) for n in TAMANHOS], append_images=ims[:-1])
    desenhar(256).save(RAIZ / "kuroko" / "web" / "icone.png", optimize=True)
