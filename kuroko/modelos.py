"""Acha e abre os modelos de IA, contornando o que costuma dar errado na pasta de downloads.

O huggingface_hub guarda o arquivo numa pasta e cria um atalho (link simbólico) para ele em outra. Há Windows que cria o
atalho e depois se recusa a abri-lo: o ONNX Runtime responde INVALID_ARGUMENT, sem dizer o motivo. Aqui o atalho não é
criado, o que já existe é resolvido antes de abrir, e o que mesmo assim não abre é baixado de novo numa pasta do Kuroko.
"""
import os
from pathlib import Path

from .andamento import passo

if os.name == "nt":
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")            # lido quando o huggingface_hub é importado
os.environ.setdefault("HF_HUB_VERBOSITY", "error")                    # o aviso de "sem HF_TOKEN" não interessa a quem traduz
ESTRAGADO = ("INVALID_ARGUMENT", "INVALID_PROTOBUF", "NO_SUCHFILE", "NO_MODEL", ": FAIL :")


def _abre(p) -> bool:
    try:
        with open(p, "rb") as f:
            return bool(f.read(1))
    except OSError:
        return False


def _recado(nome):
    passo("", texto=f"Preparando o modelo {nome} (na primeira vez ele é baixado e demora)")


def _pasta(repo: str) -> Path:
    from . import config
    return config.pasta_config() / "modelos" / repo.replace("/", "--")


def _copia(repo: str, nome: str, de_novo=False) -> str:
    """O arquivo de verdade, sem atalhos, numa pasta só do Kuroko."""
    from huggingface_hub import hf_hub_download
    p = _pasta(repo) / nome
    if de_novo or not _abre(p):
        print(f"[modelo] baixando {nome} para a pasta do Kuroko (só desta vez)", flush=True); _recado(nome)
        hf_hub_download(repo, nome, local_dir=_pasta(repo), force_download=True)
    return str(p)


def arquivo(repo: str, nome: str) -> str:
    from huggingface_hub import hf_hub_download
    if _abre(_pasta(repo) / nome):                                   # esta máquina já precisou da cópia
        return str(_pasta(repo) / nome)
    try:
        _recado(nome); p = hf_hub_download(repo, nome)
    except OSError as e:                                             # a própria biblioteca tropeça no atalho (WinError 1463); sem internet, a cópia falha com o motivo certo
        print(f"[modelo] o Windows bloqueou a pasta de downloads ({getattr(e, 'winerror', None) or type(e).__name__}); o Kuroko vai usar uma cópia própria", flush=True); return _copia(repo, nome)
    return next((c for c in (os.path.realpath(p), p) if _abre(c)), None) or _copia(repo, nome)


def abrir(repo: str, nome: str, etapa: str):
    """A sessão ONNX do modelo. Arquivo estragado é baixado de novo, uma vez."""
    from .device import Sessao
    try:
        return Sessao(arquivo(repo, nome), etapa)
    except Exception as e:
        if not any(x in str(e) for x in ESTRAGADO):
            raise
        print(f"[modelo] {nome} não abriu: {e}", flush=True)
        try:
            return Sessao(_copia(repo, nome, de_novo=True), etapa)
        except Exception as e2:
            raise RuntimeError(f"O modelo {nome} não abriu nem depois de baixar de novo. Confira a internet, o espaço em disco e o antivírus. Detalhe: {e2}") from e


def pasta(repo: str) -> str:
    """Todos os arquivos de um modelo, sem atalhos (para bibliotecas que leem a pasta inteira)."""
    from huggingface_hub import snapshot_download
    return snapshot_download(repo, local_dir=_pasta(repo))
