"""Camada limpa: a página sem os textos originais, guardada em work/limpa/NNN.png.

Redesenhar depois de editar uma tradução não precisa limpar de novo (o LaMa é a parte lenta), e é essa
camada que vai para o PSD. Ela só é refeita quando muda a página de origem ou o que precisa ser apagado.

O pincel do editor age por cima, na ordem dos traços: NNN.pincel.png guarda o resultado, e um traço novo é
aplicado sobre o que já estava pronto (sem repetir os anteriores).
"""
import hashlib, json, os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .documento import gravar
from .render import clean, lama_inpaint

VERSAO = 2      # aumente quando a limpeza mudar: as camadas antigas são refeitas


def _chave(origem: Path, plano):
    s = origem.stat()
    d = [VERSAO, s.st_size, s.st_mtime_ns, [[it["id"], it["kind"], it["box"], it.get("ocr"), it.get("segments"), st] for it, st in plano]]
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _ler(png, meta, vale):
    """(imagem, dados) guardados, se vale(dados); None se não houver, se estiver estragado ou se for de outra versão."""
    try:
        d = json.loads(meta.read_text(encoding="utf-8"))
        if vale(d):
            with Image.open(png) as im:
                return im.convert("RGB"), d
    except (OSError, ValueError, KeyError):
        pass
    return None


def _guardar(img, png, meta, dados):
    png.parent.mkdir(parents=True, exist_ok=True)
    meta.unlink(missing_ok=True)              # a chave só volta depois que a imagem nova estiver inteira
    tmp = png.with_suffix(".tmp"); img.save(tmp, "PNG", compress_level=1); os.replace(tmp, png)
    gravar(meta, json.dumps(dados))


def camada(work: Path, origem: Path, original: Image.Image, plano, tracos=()):
    """plano = [(item, estilo)] a apagar; tracos = pinceladas do editor (ver edicao.py).
    Devolve (imagem limpa, {id: True se era fundo liso})."""
    pasta = work / "limpa"; png, meta = pasta / f"{origem.stem}.png", pasta / f"{origem.stem}.json"
    ch = _chave(origem, plano); pronta = None
    if tracos:
        pp, pm = pasta / f"{origem.stem}.pincel.png", pasta / f"{origem.stem}.pincel.json"
        pronta = _ler(pp, pm, lambda d: d["chave"] == ch and d["tracos"] and d["tracos"] == list(tracos)[:len(d["tracos"])])
        if pronta and len(pronta[1]["tracos"]) == len(tracos):
            return pronta[0], {int(k): v for k, v in pronta[1]["lisos"].items()}
    base = pronta or _ler(png, meta, lambda d: d["chave"] == ch)
    if base:
        img, lisos = base[0], {int(k): v for k, v in base[1]["lisos"].items()}
    else:
        img, lisos = original.copy(), {}
        for it, estilo in plano:
            img, lisos[it["id"]] = clean(img, it, estilo)
        lisos = {k: bool(v) for k, v in lisos.items()}
        _guardar(img, png, meta, {"chave": ch, "lisos": lisos})
    if tracos:
        arr, org = np.array(img), np.asarray(original)
        for t in list(tracos)[len(pronta[1]["tracos"]) if pronta else 0:]:
            arr = pincelar(arr, org, t)
        img = Image.fromarray(arr); _guardar(img, pp, pm, {"chave": ch, "lisos": lisos, "tracos": list(tracos)})
    return img, lisos


def arquivo(work: Path, page, com_pincel):
    """A camada limpa que vale agora, ou None. com_pincel = a página tem pinceladas (o arquivo delas fica guardado
    mesmo depois de apagadas, para o desfazer ser rápido)."""
    nomes = ([f"{page}.pincel.png"] if com_pincel else []) + [f"{page}.png"]
    return next((f for n in nomes if (f := work / "limpa" / n).exists()), None)


def _mascara(traco, H, W):
    m = np.zeros((H, W), np.uint8); r = traco["r"]; pts = np.array(traco["pts"], np.int32)
    cv2.polylines(m, [pts.reshape(-1, 1, 2)], False, 255, max(1, 2 * r))
    for x, y in (traco["pts"][0], traco["pts"][-1]):
        cv2.circle(m, (x, y), r, 255, -1)
    return m


def pincelar(arr, original, traco):
    """Um traço do pincel. apagar: some com o desenho usando o fundo em volta; cor: pinta; restaurar: volta o original."""
    m = _mascara(traco, *arr.shape[:2])
    if not m.any():
        return arr
    if traco["modo"] == "restaurar":
        arr[m > 0] = original[m > 0]; return arr
    if traco["modo"] == "cor":
        c = traco["cor"]; arr[m > 0] = [int(c[i:i + 2], 16) for i in (1, 3, 5)]; return arr
    ys, xs = np.nonzero(m); f = 14                   # só a janela em volta do traço
    s = np.s_[max(0, ys.min() - f):ys.max() + f, max(0, xs.min() - f):xs.max() + f]
    anel = cv2.dilate(m[s], np.ones((2 * 6 + 1,) * 2, np.uint8)) & ~cv2.dilate(m[s], np.ones((3, 3), np.uint8))
    cor = arr[s][anel > 0]
    if len(cor):
        med = np.median(cor, axis=0)
        if (np.abs(cor - med).max(axis=1) < 16).mean() > 0.9:         # em volta é liso: pinta com a cor dele
            arr[m > 0] = med.astype(np.uint8); return arr
    return lama_inpaint(arr, m)
