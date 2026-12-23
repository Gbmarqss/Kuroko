"""O que quebra só no Windows (cp1252, módulos Unix) ou só no pacote instalado."""
import os, re, subprocess, sys
from pathlib import Path
from kuroko import metrics
from kuroko.fontmatch import FONTS

RAIZ = Path(__file__).resolve().parent.parent


def test_monitor_mede_memoria():
    assert metrics.Monitor().start().stop()["ram_pico_mb"] > 1


def test_texto_sempre_em_utf8():
    ruins = [f"{p.name}: {l.strip()}" for p in (RAIZ / "kuroko").glob("*.py") for l in p.read_text(encoding="utf-8").splitlines()
             if re.search(r"read_text\(\)|text=True(?!, encoding)", l)]
    assert not ruins


def test_terminal_cp1252_nao_derruba():
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "-c", "from kuroko.config import terminal_utf8; terminal_utf8(); print('日本語 → ok')"],
                       capture_output=True, env=env, cwd=RAIZ)
    assert r.returncode == 0 and "日本語 → ok" in r.stdout.decode("utf-8")


def test_fontes_vao_no_pacote():
    assert FONTS.parent == RAIZ / "kuroko" and len(list(FONTS.glob("*.ttf"))) > 30
