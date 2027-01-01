"""Cópia dos arquivos prontos para a pasta que a pessoa escolheu: outro disco, pasta da rede ou pasta sincronizada.

A pasta da obra vale mais que a geral. Na geral, cada obra ganha a sua subpasta; na da obra, os arquivos vão direto."""
import os, secrets, shutil, zipfile
from pathlib import Path

from . import config

TIPOS = {"cbz": ".cbz", "pdf": " - prova.pdf", "png": " - PNG.zip"}


def conferir(caminho):
    """Caminho pronto para uso, ou ValueError com o motivo. Cria a pasta e testa a gravação."""
    t = str(caminho or "").strip().strip('"')
    if not t:
        raise ValueError("escolha uma pasta")
    p = Path(t).expanduser()
    if not p.is_absolute():
        raise ValueError("escreva o caminho completo da pasta")
    try:
        p.mkdir(parents=True, exist_ok=True); f = p / f".kuroko-{secrets.token_hex(4)}"; f.write_bytes(b""); f.unlink()
    except OSError as e:
        raise ValueError(f"não dá para gravar em {p}: {e.strerror or e}. Se for pasta da rede, confira se ela está conectada")
    return p


def destino(raiz: Path, bib):
    """Pasta onde esta obra é entregue, ou None (os arquivos ficam só na biblioteca)."""
    if bib.get("pasta_exportar"):
        return Path(bib["pasta_exportar"])
    geral = config.ler_cfg().get("pasta_exportar")
    return Path(geral) / raiz.name if geral else None


def entregar(raiz: Path, cdir: Path, nome, tipos, dest: Path):
    """Copia os arquivos do capítulo. Cada um só aparece no destino quando está inteiro."""
    conferir(dest); feitos = []
    for t in tipos:
        alvo = dest / f"{nome}{TIPOS[t]}"; tmp = dest / f".{secrets.token_hex(4)}.kuroko"
        try:
            if t == "png":
                with zipfile.ZipFile(tmp, "w") as z:
                    for f in sorted((cdir / "output").glob("*.png")):
                        z.write(f, f.name)
            else:
                shutil.copyfile(raiz / alvo.name, tmp)
            os.replace(tmp, alvo); feitos.append(alvo.name)
        except OSError as e:
            raise ValueError(f"não deu para gravar {alvo.name} em {dest}: {e.strerror or e}")
        finally:
            tmp.unlink(missing_ok=True)
    return feitos
