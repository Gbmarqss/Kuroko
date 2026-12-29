"""O Kuroko como programa instalado: abre a janela, reaproveita o que já está ligado e encerra quando ela fecha."""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kuroko import config, device, fila, janela

RAIZ = Path(__file__).resolve().parent.parent


def test_vigia_so_encerra_sem_janela_e_sem_trabalho(monkeypatch):
    from types import SimpleNamespace as N
    monkeypatch.setattr(janela, "SEM_JANELA", 2); agora = [0.0]; srv = N(should_exit=False); vivos = {"n": 0}; ocupado = [False]
    def passar(s):                                    # uma linha do tempo: abre, fecha com tradução rodando, a tradução acaba
        agora[0] += 1; vivos["n"] = int(5 < agora[0] < 20); ocupado[0] = agora[0] < 40
        assert agora[0] < 60
    monkeypatch.setattr(janela.time, "sleep", passar); monkeypatch.setattr(janela.time, "monotonic", lambda: agora[0])
    janela._vigiar(srv, vivos, lambda: ocupado[0]); assert srv.should_exit and 41 < agora[0] < 45


def _esperar(fn, s=40):
    fim = time.time() + s
    while time.time() < fim:
        if v := fn():
            return v
        time.sleep(.2)
    raise AssertionError("demorou demais")


def test_abre_reaproveita_e_encerra(isolado, monkeypatch):
    for p in janela.PORTAS:                            # um Kuroko de verdade aberto nesta máquina não entra no teste
        if janela._e_kuroko(p):
            pytest.skip("há um Kuroko aberto")
    marca = isolado / "aberto.txt"; nav = isolado / ("nav.cmd" if os.name == "nt" else "nav.sh")
    nav.write_text(f'@echo %1>>"{marca}"\r\n' if os.name == "nt" else f'#!/bin/sh\necho "$1" >> "{marca}"\n'); nav.chmod(0o755)
    env = dict(os.environ, KUROKO_NAVEGADOR=str(nav), KUROKO_FECHAR_APOS="1"); cmd = [sys.executable, "-m", "kuroko.janela"]
    abertas = lambda: marca.read_text().count("--app") if marca.exists() else 0
    p = subprocess.Popen(cmd, env=env, cwd=RAIZ)
    try:
        _esperar(lambda: abertas() == 1); porta = _esperar(lambda: next((n for n in janela.PORTAS if janela._e_kuroko(n)), None))
        assert janela._pedir(porta, "/api/app")["janela"] is True
        assert subprocess.run(cmd, env=env, cwd=RAIZ, timeout=30).returncode == 0; _esperar(lambda: abertas() == 2)      # 2ª vez no atalho: só outra janela
        r = urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/vivo", timeout=10); r.readline(); time.sleep(2.5); assert p.poll() is None
        r.close(); assert p.wait(30) == 0                                                                              # fechou a janela: encerra
    finally:
        p.kill()


def test_dispositivo_da_tela_vale_nos_processos(isolado, monkeypatch):
    from kuroko.app import app
    monkeypatch.delenv("MANGA_DEVICE", raising=False); c = TestClient(app, base_url="http://127.0.0.1")
    assert config.ambiente()["MANGA_DEVICE"] == "auto" and c.post("/api/config", json={"dispositivo": "xx"}).status_code == 400
    c.post("/api/config", json={"dispositivo": "cpu"}); assert config.ambiente()["MANGA_DEVICE"] == "cpu" and c.get("/api/sistema").json()["escolhido"] == "cpu"
    monkeypatch.setenv("MANGA_DEVICE", "cuda"); assert config.ambiente()["MANGA_DEVICE"] == "cuda"                      # o do sistema vale mais


def test_medir_volta_o_que_estava_e_diz_o_que_falhou(monkeypatch):
    from kuroko import detect
    dml = "DmlExecutionProvider"; monkeypatch.setattr(device, "disponiveis", lambda: [dml, device.CPU]); monkeypatch.setenv("MANGA_DEVICE", "auto")
    def falso(img):
        if os.environ["MANGA_DEVICE"] == "dml":
            raise RuntimeError("driver")
        device.USO["deteccao"] = device.CPU
    monkeypatch.setattr(detect, "detect", falso); r = device.medir(); assert r[0] == (dml, None) and r[1][0] == device.CPU and r[1][1] is not None and os.environ["MANGA_DEVICE"] == "auto"


def test_instalar_japones(isolado, monkeypatch):
    from kuroko import app as a
    fake = isolado / "py.py"; fake.write_text("import sys; print(' '.join(sys.argv[1:])); sys.exit(1)")
    pedidos = []; velho = subprocess.Popen
    monkeypatch.setattr(a.subprocess, "Popen", lambda cmd, **k: (pedidos.append(cmd), velho([sys.executable, str(fake), *cmd[1:]], **k))[1]); c = TestClient(a.app, base_url="http://127.0.0.1")
    c.post("/api/japones"); r = _esperar(lambda: (j := c.get("/api/japones").json())["estado"] != "instalando" and j)
    assert r["estado"] == "erro" and "manga-ocr" in r["linha"] and pedidos[0][1:4] == ["-m", "pip", "install"]; a.JAPONES.update(estado="", linha="")


def test_python_com_terminal(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pythonw.exe")); assert config.python() == str(tmp_path / "python.exe")


def test_todo_pedido_da_interface_existe_no_processo_do_editor():
    import re
    from kuroko import estudio
    pedidos = set(re.findall(r'(?:_estudio|ESTUDIO\.pedir)\(\s*"(\w+)"', (RAIZ / "kuroko" / "app.py").read_text(encoding="utf-8")))
    assert "medir" in pedidos and pedidos <= set(estudio.FUNCOES)


def test_telas_nao_esperam_os_programas_das_ias(isolado, monkeypatch):
    """Voltar para Início ou para a obra não abre claude/codex/agy; só a conferência em segundo plano abre, e uma vez por versão."""
    from kuroko import app as a, provedores
    prog = isolado / "claude.exe"; prog.write_text("x"); abertos = []
    monkeypatch.setattr(provedores, "binario", lambda n: str(prog) if n == "claude" else None)
    monkeypatch.setattr(a, "_ping_local", lambda: None); monkeypatch.setattr(provedores, "_VERSOES", {})
    monkeypatch.setattr(provedores.subprocess, "run", lambda cmd, **k: (abertos.append(cmd), type("R", (), {"stdout": f"v{len(abertos)}\n", "stderr": ""}))[1])
    c = TestClient(a.app, base_url="http://127.0.0.1"); cc = lambda q="": next(p for p in c.get("/api/sistema" + q).json()["provedores"] if p["id"] == "claude-code")
    assert cc()["pronto"] and cc()["detalhe"] == "instalado" and not abertos
    assert cc("?conferir=true")["detalhe"] == "v1" and cc()["detalhe"] == "v1" and cc("?conferir=true")["detalhe"] == "v1" and len(abertos) == 1
    os.utime(prog, (1, 1)); assert cc("?conferir=true")["detalhe"] == "v2"                                            # programa atualizado


def test_sem_webview_cai_para_o_navegador(monkeypatch):
    from types import SimpleNamespace as N
    from kuroko import visor
    abriu = []; velho = subprocess.Popen; monkeypatch.setattr(janela, "os", N(name="nt", environ={})); monkeypatch.setattr(janela, "_no_navegador", abriu.append)
    monkeypatch.setitem(janela._VISOR, "p", None); codigo = ["import sys; sys.exit(3)"]
    monkeypatch.setattr(janela, "subprocess", N(PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT, DEVNULL=subprocess.DEVNULL,
                                                Popen=lambda cmd, **k: velho([sys.executable, "-c", codigo[0]], stdin=subprocess.PIPE)))
    assert visor.SEM_VISOR == 3; janela.abrir("http://x/"); _esperar(lambda: abriu == ["http://x/"], 10)
    codigo[0] = "import sys; sys.stdin.readline()"; janela.abrir("http://x/"); p = janela._VISOR["p"]; janela.abrir("http://x/")
    assert p.wait(10) == 0 and janela._VISOR["p"] is p and len(abriu) == 1                                            # 2º clique: a mesma janela


def test_icone_tem_os_tamanhos_do_windows():
    from PIL import Image
    ico = Image.open(RAIZ / "kuroko" / "web" / "icone.ico"); assert {(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 256)} <= ico.info["sizes"]
    ico.size = (256, 256); assert ico.convert("RGBA").getpixel((0, 0))[3] == 0                                        # canto transparente


def test_iniciado_com_m_usa_o_mesmo_modulo_que_o_app(monkeypatch):
    """`python -m kuroko.janela` não pode guardar a janela numa cópia que /api/janela não enxerga."""
    import runpy
    chamou = []; monkeypatch.setattr(janela, "main", lambda: chamou.append(1))
    runpy.run_module("kuroko.janela", run_name="__main__"); assert chamou == [1]
