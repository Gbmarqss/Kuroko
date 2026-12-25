"""Camada limpa: a página sem os textos originais, guardada em work/limpa/NNN.png.

Redesenhar depois de editar uma tradução não precisa limpar de novo (o LaMa é a parte lenta), e é essa
camada que vai para o PSD. Ela só é refeita quando muda a página de origem ou o que precisa ser apagado.
"""
import hashlib, json, os
from pathlib import Path

from PIL import Image

from .documento import gravar
from .render import clean

VERSAO = 1      # aumente quando a limpeza mudar: as camadas antigas são refeitas


def _chave(origem: Path, plano):
    s = origem.stat()
    d = [VERSAO, s.st_size, s.st_mtime_ns, [[it["id"], it["kind"], it["box"], it.get("ocr"), it.get("segments"), st] for it, st in plano]]
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def camada(work: Path, origem: Path, original: Image.Image, plano):
    """plano = [(item, estilo)] a apagar. Devolve (imagem limpa, {id: True se era fundo liso})."""
    pasta = work / "limpa"; png, meta = pasta / f"{origem.stem}.png", pasta / f"{origem.stem}.json"
    ch = _chave(origem, plano)
    try:
        d = json.loads(meta.read_text(encoding="utf-8"))
        if d["chave"] == ch:
            with Image.open(png) as im:
                return im.convert("RGB"), {int(k): v for k, v in d["lisos"].items()}
    except (OSError, ValueError, KeyError):
        pass
    img, lisos = original.copy(), {}
    for it, estilo in plano:
        img, lisos[it["id"]] = clean(img, it, estilo)
    lisos = {k: bool(v) for k, v in lisos.items()}
    pasta.mkdir(parents=True, exist_ok=True)
    meta.unlink(missing_ok=True)              # a chave só volta depois que a imagem nova estiver inteira
    tmp = png.with_suffix(".tmp"); img.save(tmp, "PNG", compress_level=1); os.replace(tmp, png)
    gravar(meta, json.dumps({"chave": ch, "lisos": lisos}))
    return img, lisos
