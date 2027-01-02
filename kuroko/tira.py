"""Tira contínua (webtoon, manhwa): refaz os cortes entre arquivos para nenhum passar no meio de um balão.

Na entrada, `preparar` confere cada corte entre arquivos. Os que caem em lugar livre ficam onde estão; os que
partem um balão ou um texto andam até o espaço livre mais próximo, e arquivo comprido demais é dividido. Daí em
diante cada arquivo é um bloco com balões inteiros, e leitura, tradução, limpeza e editor funcionam como em página.
Na saída, `fatiar` corta a tira traduzida no tamanho pedido pela plataforma, também sem partir balão.
"""
import io, json, os, shutil, zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import edicao, revisao
from .detect import detect
from .documento import Documento, Paginas, TIRA, PAGINA, ORIGEM, chegou_em_png, gravar, guardar_png

ALVO, LIMITE = 2.0, 3.0      # altura do bloco em larguras: arquivo acima do limite é dividido em blocos perto do alvo


def sugerir(tamanhos):
    """[(largura, altura)] -> formato provável. Página de mangá tem proporção perto de 1,4; fatia de webtoon, 1,6 ou mais."""
    r = sorted(h / max(1, w) for w, h in tamanhos)
    if not r:
        return PAGINA
    return TIRA if r[len(r) // 2] >= 1.58 or r[-1] >= 3 else PAGINA


def definir(biblia: dict, cap: Path):
    """Formato da obra: o já escolhido ou, na primeira remessa de uma obra nova, o palpite pelo tamanho das imagens.
    Obra que já tem outro capítulo (feito antes de existir esta opção) continua em páginas. Devolve True se adivinhou."""
    if biblia.get("formato"):
        return False
    if (cap / "work" / "tira.json").exists():       # caiu depois de montar a tira e antes de salvar a obra
        biblia["formato"] = TIRA
        return True
    novo = not (cap / "work").exists() and len(list(cap.parent.glob("cap*"))) == 1
    biblia["formato"] = sugerir([(f.largura, f.altura) for f in Documento.montar(cap / "input").folhas]) if novo else PAGINA
    return novo


def do_capitulo(work: Path, biblia: dict):
    """Formato deste capítulo: aquele em que ele foi lido. Trocar o formato da obra só vale para os ainda não lidos."""
    if (work / "tira.json").exists():
        return TIRA
    if any(p.stem.isdigit() for p in work.glob("*.json")):
        try:
            return json.loads((work / "documento.json").read_text(encoding="utf-8"))["tipo"]
        except (OSError, ValueError, KeyError):
            return PAGINA                       # lido antes de existir o formato tira
    return biblia.get("formato", PAGINA)


# ------------------------------------------------------------------ cortes
def livre(y, faixas):
    return not any(a < y < b for a, b in faixas)


def mais_perto(y, faixas, lo, hi):
    """Posição livre mais próxima de y dentro de [lo, hi], ou None."""
    cand = [y] + [v for f in faixas for v in f]
    cand = [c for c in cand if lo <= c <= hi and livre(c, faixas)]
    return min(cand, key=lambda c: abs(c - y)) if cand else None


def trecho(doc: Documento, abrir, y0, y1):
    """Pedaço [y0, y1) da tira. Arquivo mais estreito que os vizinhos é completado repetindo a borda, sem faixa branca."""
    partes = doc.para_folhas([0, y0, doc.largura, y1])
    ims = [abrir(n).crop(b) for n, b in partes]
    if len(ims) == 1:
        return ims[0]
    W = max(i.width for i in ims)
    out = Image.new("RGB", (W, y1 - y0)); y = 0
    for i in ims:
        out.paste(alargar(i, W), (0, y)); y += i.height
    return out


def alargar(im, W):
    if im.width >= W:
        return im
    a = (W - im.width) // 2
    return Image.fromarray(np.pad(np.asarray(im), ((0, 0), (a, W - im.width - a), (0, 0)), mode="edge"))


def _faixas(im, y0, margem):
    """Faixas de altura (na tira) ocupadas por balão ou texto. Limiar baixo: na dúvida, não corta ali."""
    return [(d["box"][1] + y0 - margem, d["box"][3] + y0 + margem) for d in detect(im, 0.25)]


def _lisa(im, y, r=2):
    """As linhas em volta de y têm uma cor só? Então nada atravessa o corte e dispensa o detector."""
    a = np.asarray(im.crop((0, max(0, y - r), im.width, min(im.height, y + r))), dtype=np.int16)
    return a.size > 0 and int((a.max(axis=(0, 1)) - a.min(axis=(0, 1))).max()) <= 8


def planejar(doc: Documento, abrir):
    """Posições de corte na tira (sem o 0 e sem o fim)."""
    W = doc.largura; jan, margem = int(0.8 * W), max(8, int(0.015 * W))
    quer = []
    for f in doc.folhas:
        n = round(f.altura / (ALVO * f.largura)) if f.altura > LIMITE * f.largura else 1
        quer += [(f.y + f.altura * k // n, False) for k in range(1, n)] + [(f.y + f.altura, True)]
    cortes, ant = [], 0
    for c, _ in quer[:-1]:
        lo, hi = max(ant + W // 4, c - jan), min(doc.altura - W // 8, c + jan)
        ini, fim = max(0, c - jan), min(doc.altura, c + jan)
        im = trecho(doc, abrir, ini, fim)
        if _lisa(im, c - ini):
            novo = c
        else:
            novo = mais_perto(c, _faixas(im, ini, margem), lo, hi)
        if novo is not None and novo > ant:      # sem lugar livre por perto: os dois arquivos viram um bloco só
            cortes.append(int(novo)); ant = int(novo)
    return cortes


def preparar(cap: Path):
    """Refaz os cortes de cap/input. Os arquivos recebidos ficam guardados em cap/original quando algo muda.
    Pode ser interrompido e chamado de novo. Devolve quantos cortes mudaram (None = não se aplica)."""
    ent, orig, novo, work = cap / "input", cap / "original", cap / "input.novo", cap / "work"
    marca = work / "tira.json"
    if orig.exists() and not ent.exists() and novo.exists():     # caiu no meio da troca de pastas
        os.replace(novo, ent)
    if marca.exists() or orig.exists():
        return 0
    if any(p.stem.isdigit() for p in work.glob("*.json")):
        print("[tira] capítulo já lido como páginas soltas: cortes mantidos. Para refazer, apague e adicione de novo.")
        return None
    doc = Documento.montar(ent, TIRA)
    if not doc.folhas:
        return None
    arqs = {p.stem: p for p in ent.iterdir()}; abrir = Paginas(arqs.values()).__getitem__
    cortes = planejar(doc, abrir)
    fins = [f.y + f.altura for f in doc.folhas]
    work.mkdir(parents=True, exist_ok=True)
    mudou = len(set(cortes + [doc.altura]) ^ set(fins))
    if mudou:
        shutil.rmtree(novo, ignore_errors=True); novo.mkdir()
        veio = {ORIGEM: "PNG"} if all(map(chegou_em_png, arqs.values())) else {}
        inicio = {(f.y, f.y + f.altura): f.nome for f in doc.folhas}
        for k, (a, b) in enumerate(zip([0] + cortes, cortes + [doc.altura]), 1):
            dest = novo / f"{k:03d}.png"
            if (a, b) in inicio and arqs[inicio[a, b]].suffix.lower() == ".png":
                shutil.copy2(arqs[inicio[a, b]], dest)
            else:
                im = trecho(doc, abrir, a, b); im.info.update(veio); guardar_png(im, dest)
        os.replace(ent, orig); os.replace(novo, ent)
        print(f"[tira] {len(doc.folhas)} arquivos viraram {len(cortes) + 1} blocos, sem balão cortado", flush=True)
    gravar(marca, json.dumps({"arquivos": len(doc.folhas), "blocos": len(cortes) + 1, "mudou": mudou}))
    return mudou


# ------------------------------------------------------------------ saída por plataforma
MB = 1_000_000
SAIDAS = {
    "webtoon": {"nome": "WEBTOON", "larg": 800, "alt": 1280, "esticar": False, "arquivo": 2 * MB, "total": 20 * MB, "max": 100,
                "texto": "até 800 × 1280 px e 2 MB por imagem"},
    "720": {"nome": "Fatias 720", "larg": 720, "alt": 1000, "esticar": True, "texto": "720 × até 1000 px"},
    "760": {"nome": "Fatias 760", "larg": 760, "alt": 1000, "esticar": True, "texto": "760 × até 1000 px"},
}


def ocupadas(doc: Documento, work: Path, relatorio: dict):
    """Faixas da tira com balão, texto original ou texto traduzido (a legenda pode sair do lugar do original)."""
    out = []; ed = revisao.ler(work)
    for f in doc.folhas:
        for it in edicao.pagina(work, f.nome, ed)["items"]:
            for b in (it["box"], it.get("bubble")):
                if b:
                    out.append((f.y + max(0, b[1]), f.y + min(f.altura, b[3])))
    for r in relatorio.get("items", []):
        if r.get("rect") and r["page"] in doc._nome:
            f = doc.folha(r["page"]); out.append((f.y + max(0, r["rect"][1]), f.y + min(f.altura, r["rect"][3])))
    return out


def cortes_saida(altura, maximo, faixas, lisa=lambda y: False, margem=6):
    """Cortes de até `maximo` px, o mais baixo possível em cada fatia, de preferência entre quadros.
    Devolve (cortes, quantos tiveram de passar por cima de balão)."""
    fx = [(a - margem, b + margem) for a, b in faixas]; cortes, forcados, y = [], 0, 0
    while altura - y > maximo:
        fim = y + maximo; perto = [f for f in fx if f[1] > y and f[0] < fim]
        livres = [c for c in range(fim, y + maximo // 4, -4) if livre(c, perto)]
        livres = [c for c in livres if altura - c >= maximo // 4] or livres       # sem deixar uma lasca no fim
        bons = [c for c in livres if c > y + maximo * 0.6]
        c = next((c for c in bons if lisa(c)), None) or (livres[0] if livres else None)
        if c is None:
            c = fim; forcados += 1
        cortes.append(c); y = c
    return cortes, forcados


def fatiar(cap: Path, saida: str, destino: Path):
    """Gera o .zip de fatias JPG. Devolve {"imagens", "tamanho", "avisos"}."""
    cfg = SAIDAS[saida]; doc = Documento.montar(cap / "output", TIRA)
    if not doc.folhas:
        raise ValueError("capítulo ainda não traduzido")
    abrir = Paginas((cap / "output").glob("*.png")).__getitem__
    try:
        rel = json.loads((cap / "output" / "relatorio.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rel = {}
    esc = cfg["larg"] / doc.largura
    if not cfg["esticar"]:
        esc = min(1.0, esc)
    larg, maximo = round(doc.largura * esc), int(cfg["alt"] / esc)

    def lisa(y):
        nome, b = doc.para_folhas([0, y - 1, doc.largura, y])[0]
        return _lisa(abrir(nome), b[1])
    cortes, forcados = cortes_saida(doc.altura, maximo, ocupadas(doc, cap / "work", rel), lisa)
    lim = [0] + cortes + [doc.altura]

    def imagens():
        for a, b in zip(lim, lim[1:]):
            im = alargar(trecho(doc, abrir, a, b), doc.largura)
            alt = min(cfg["alt"], max(1, round((b - a) * esc)))
            yield im if im.size == (larg, alt) else im.resize((larg, alt), Image.LANCZOS)

    for q in (93, 86, 78):       # baixa a qualidade só se passar do limite da plataforma
        jpgs = []
        for im in imagens():
            buf = io.BytesIO(); im.save(buf, "JPEG", quality=q, subsampling=0 if q > 90 else 2); jpgs.append(buf.getvalue())
        if max(map(len, jpgs)) <= cfg.get("arquivo", 1e12) and sum(map(len, jpgs)) <= cfg.get("total", 1e12):
            break
    tmp = destino.with_name(destino.name + ".tmp")
    with zipfile.ZipFile(tmp, "w") as z:
        for k, b in enumerate(jpgs, 1):
            z.writestr(f"{k:03d}.jpg", b)
    os.replace(tmp, destino)
    total, avisos = sum(map(len, jpgs)), []
    if forcados:
        avisos.append(f"{forcados} balão(ões) mais alto(s) que a fatia: o corte passou por cima")
    if len(jpgs) > cfg.get("max", 10 ** 9):
        avisos.append(f"{len(jpgs)} imagens, e a plataforma aceita {cfg['max']}: divida o episódio")
    if total > cfg.get("total", 1e12) or max(map(len, jpgs)) > cfg.get("arquivo", 1e12):
        avisos.append("acima do limite de tamanho da plataforma mesmo com mais compressão")
    return {"imagens": len(jpgs), "tamanho": total, "avisos": avisos}
