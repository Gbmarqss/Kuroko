"""Versão do programa e as notas dela no CHANGELOG.md, para a publicação automática (.github/workflows/instalador.yml).

python packaging/notas.py            mostra a versão
python packaging/notas.py notas.md   confere que há notas desta versão e as grava no arquivo
"""
import re, sys, tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def versao():
    v = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        raise SystemExit(f"versão fora do formato 1.2.3: {v}")
    return v


def notas(v, texto):
    m = re.search(rf"^## {re.escape(v)}(?![\d.])[^\n]*\n(.*?)(?=^## |\Z)", texto, re.M | re.S)
    if not m or not m[1].strip():
        raise SystemExit(f"falta a seção '## {v}' no CHANGELOG.md")
    return m[1].strip() + "\n"


if __name__ == "__main__":
    v = versao()
    if sys.argv[1:]:
        Path(sys.argv[1]).write_text(notas(v, (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")), encoding="utf-8")
    print(v)
