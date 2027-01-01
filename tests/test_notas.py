"""A publicação automática usa a versão do programa e as notas dela no CHANGELOG."""
import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
_s = importlib.util.spec_from_file_location("notas", RAIZ / "packaging" / "notas.py"); N = importlib.util.module_from_spec(_s); _s.loader.exec_module(N)


def test_a_versao_atual_tem_notas():
    assert len(N.notas(N.versao(), (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8"))) > 40


def test_so_as_notas_da_versao():
    t = "# Mudanças\n\n## 1.10.0\n\nnova\n\n### Parte\n- a\n\n## 1.1.0\n\nvelha\n"
    assert N.notas("1.10.0", t) == "nova\n\n### Parte\n- a\n" and N.notas("1.1.0", t) == "velha\n"
    for v in ("1.0.0", "1.1"):
        with pytest.raises(SystemExit):
            N.notas(v, t)
