"""Registro de erros: um arquivo de texto na pasta de configuração, com tamanho limitado (registros/erros.log).

Só o processo da interface escreve aqui. Chaves, e-mails e o nome da pasta do usuário saem antes de gravar, porque
este é o arquivo que a pessoa copia para pedir ajuda.
"""
import os, re, threading, time
from datetime import datetime
from pathlib import Path

from . import config

TAMANHO, GUARDADOS = 512_000, 3          # bytes por arquivo e quantos antigos ficam
REPETIDO = 60                            # s: o mesmo erro de novo neste intervalo não enche o arquivo
_TRAVA = threading.Lock(); _VISTOS = {}
CABECA = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| (erro|aviso) \| ([^|]*) \| (.*)$")
SEGREDOS = [(re.compile(r"\b(?:sk-[\w-]{8,}|AIza[\w-]{20,}|gh[pousr]_\w{20,}|eyJ[\w-]{10,}\.[\w.-]+)"), "***"),
            (re.compile(r"(bearer\s+)[^\s\"',}]+", re.I), r"\1***"),
            (re.compile(r"((?:api[_-]?key|token|secret|senha|password|authorization)[\"']?\s*[:=]\s*[\"']?)(?!bearer)[^\s\"',}]+", re.I), r"\1***"),
            (re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]+\.[\w.-]+"), "(e-mail)")]


def pasta():
    p = config.pasta_config() / "registros"; p.mkdir(parents=True, exist_ok=True)
    return p


def limpo(t):
    t = str(t)
    from .servicos import VAR
    for var in [*config.CHAVES.values(), *VAR.values()]:
        if len(v := os.environ.get(var, "")) >= 8:
            t = t.replace(v, "***")
    for er, por in SEGREDOS:
        t = er.sub(por, t)
    casa = str(Path.home())
    if len(casa) > 3:
        for c in (casa.replace("\\", "\\\\"), casa, casa.replace("\\", "/")):
            t = re.sub(re.escape(c) + r"(?![\w.-])", "~", t, flags=re.I if os.name == "nt" else 0)
    return t


def _girar(f):
    if not f.exists() or f.stat().st_size < TAMANHO:
        return
    for i in range(GUARDADOS, 0, -1):
        de = f if i == 1 else f.with_suffix(f".{i - 1}.log")
        if de.exists():
            os.replace(de, f.with_suffix(f".{i}.log"))


def anotar(onde, texto, detalhe="", nivel="erro"):
    """Nunca levanta exceção: registrar um erro não pode causar outro."""
    try:
        texto = " ".join(limpo(str(texto)[:4000]).split())[:600] or "erro sem mensagem"; detalhe = limpo(str(detalhe)[-20000:]).strip()[-8000:]; agora = time.time()
        with _TRAVA:
            k = (onde, texto)
            if agora - _VISTOS.get(k, 0) < REPETIDO:
                return
            if len(_VISTOS) > 300:
                _VISTOS.clear()
            _VISTOS[k] = agora; f = pasta() / "erros.log"; _girar(f)
            with f.open("a", encoding="utf-8") as s:
                s.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {nivel} | {onde.replace('|', '/')} | {texto}\n")
                s.writelines(f"    {l}\n" for l in detalhe.splitlines())
    except Exception:
        pass


def ultimos(n=30):
    """Do mais novo para o mais antigo."""
    out = []
    for f in (pasta() / "erros.1.log", pasta() / "erros.log"):
        try:
            ls = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for l in ls:
            if m := CABECA.match(l):
                out.append({"quando": m[1], "nivel": m[2], "onde": m[3].strip(), "texto": m[4], "detalhe": ""})
            elif out and l.startswith("    "):
                out[-1]["detalhe"] += l[4:] + "\n"
    return out[::-1][:n]
