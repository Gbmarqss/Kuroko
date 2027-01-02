"""Modelo do capítulo: páginas soltas (mangá) ou uma tira contínua fatiada em arquivos (webtoon, manhwa).

O resto do programa trabalha com caixas [x0, y0, x1, y1]. Em `pagina`, cada arquivo tem as suas coordenadas.
Em `tira`, os arquivos são empilhados (centralizados na largura) e existe também a coordenada da tira inteira,
para achar e desenhar um balão cortado entre dois arquivos. Nada aqui carrega a tira toda na memória.
"""
import json, os
from bisect import bisect_right
from dataclasses import dataclass, asdict
from pathlib import Path

from PIL import Image
from PIL.PngImagePlugin import PngInfo

PAGINA, TIRA = "pagina", "tira"
EXT = (".png", ".jpg", ".jpeg", ".webp")
ORIGEM = "Kuroko-origem"                 # nota dentro do PNG de input: em que formato a página chegou


def gravar(caminho: Path, texto: str):
    """Grava de uma vez: queda no meio não deixa arquivo pela metade."""
    tmp = caminho.with_name(caminho.name + ".tmp"); tmp.write_text(texto, encoding="utf-8"); os.replace(tmp, caminho)


def abrir_rgb(origem):
    """Abre em RGB (caminho ou arquivo em memória). Fundo transparente vira branco; sem isso aparecem as cores
    escondidas embaixo da transparência, comuns em PNG de webtoon."""
    with Image.open(origem) as im:
        veio = im.info.get(ORIGEM) or im.format
        if "A" in im.getbands() or "transparency" in im.info:
            im = im.convert("RGBA"); fundo = Image.new("RGBA", im.size, "white")
            im = Image.alpha_composite(fundo, im)
        im = im.convert("RGB"); im.info[ORIGEM] = veio
        return im


def guardar_png(img, destino, compress_level=3):
    """Grava a página recebida, sem perda, com o formato em que ela chegou: o CBZ sai nesse formato."""
    meta = PngInfo()
    if img.info.get(ORIGEM):
        meta.add_text(ORIGEM, img.info[ORIGEM])
    img.save(destino, "PNG", compress_level=compress_level, pnginfo=meta)


def chegou_em_png(pagina):
    """A página recebida era PNG? JPEG, WebP e capítulo antigo (que não guardava o formato): não."""
    with Image.open(pagina) as im:
        return im.info.get(ORIGEM) == "PNG"


@dataclass
class Folha:
    nome: str          # nome do arquivo sem extensão ("001")
    largura: int
    altura: int
    x: int = 0         # posição do canto na tira (0 em página)
    y: int = 0


class Documento:
    def __init__(self, tipo, folhas):
        if tipo not in (PAGINA, TIRA):
            raise ValueError(f"tipo de documento desconhecido: {tipo}")
        self.tipo, self.folhas = tipo, folhas
        self.largura = max((f.largura for f in folhas), default=0)
        y = 0
        for f in folhas:
            f.x, f.y = ((self.largura - f.largura) // 2, y) if tipo == TIRA else (0, 0)
            y += f.altura
        self.altura = y if tipo == TIRA else max((f.altura for f in folhas), default=0)
        self._nome = {f.nome: f for f in folhas}

    @classmethod
    def montar(cls, pasta: Path, tipo=PAGINA):
        folhas = []
        for p in sorted(p for p in Path(pasta).iterdir() if p.suffix.lower() in EXT):
            with Image.open(p) as im:                 # lê só o cabeçalho
                folhas.append(Folha(p.stem, *im.size))
        return cls(tipo, folhas)

    @classmethod
    def ler(cls, arquivo: Path):
        d = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        return cls(d["tipo"], [Folha(**f) for f in d["folhas"]])

    def salvar(self, arquivo: Path):
        gravar(Path(arquivo), json.dumps({"tipo": self.tipo, "largura": self.largura, "altura": self.altura,
                                          "folhas": [asdict(f) for f in self.folhas]}, ensure_ascii=False, indent=1))

    def folha(self, nome) -> Folha:
        return self._nome[nome]

    def para_tira(self, nome, box):
        """Caixa do arquivo -> caixa na tira."""
        f = self._nome[nome]
        return [box[0] + f.x, box[1] + f.y, box[2] + f.x, box[3] + f.y]

    def para_folhas(self, box):
        """Caixa na tira -> [(arquivo, pedaço da caixa dentro dele)], de cima para baixo."""
        if self.tipo != TIRA:
            raise ValueError("só existe em documento de tira")
        out = []; i = max(0, bisect_right([f.y for f in self.folhas], box[1]) - 1)
        for f in self.folhas[i:]:
            if f.y >= box[3]:
                break
            b = [max(0, box[0] - f.x), max(0, box[1] - f.y), min(f.largura, box[2] - f.x), min(f.altura, box[3] - f.y)]
            if b[2] > b[0] and b[3] > b[1]:
                out.append((f.nome, b))
        return out

    def recorte(self, abrir, box, fundo="white"):
        """Imagem de um trecho da tira, juntando os arquivos que ele cruza. abrir(nome) -> Image."""
        im = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), fundo)
        for nome, b in self.para_folhas(box):
            f = self._nome[nome]
            im.paste(abrir(nome).crop(b), (b[0] + f.x - box[0], b[1] + f.y - box[1]))
        return im


class Paginas:
    """Imagens abertas só quando pedidas, com as últimas na memória (capítulo longo não enche a RAM).
    A imagem devolvida é compartilhada: quem for desenhar nela usa .copy()."""

    def __init__(self, caminhos, guardar=3):
        self.caminhos = {p.stem: p for p in caminhos}; self.guardar, self._mem = guardar, {}

    def __contains__(self, nome):
        return nome in self.caminhos

    def __getitem__(self, nome):
        im = self._mem.pop(nome, None)
        if im is None:
            im = abrir_rgb(self.caminhos[nome])
        self._mem[nome] = im
        while len(self._mem) > self.guardar:
            self._mem.pop(next(iter(self._mem)))
        return im
