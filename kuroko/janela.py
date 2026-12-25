"""O Kuroko como programa instalado: python -m kuroko.janela (é o que o atalho do Windows abre).

Sobe o servidor local sem terminal, abre a interface numa janela própria (Edge ou Chrome em modo aplicativo; senão, o
navegador padrão) e encerra sozinho quando a janela é fechada. Tradução em andamento termina antes. Abrir o atalho de
novo com o Kuroko ligado só abre outra janela. O registro fica em kuroko.log, na pasta de configuração.
"""
import json, os, shutil, socket, subprocess, sys, threading, time, urllib.request, webbrowser
from pathlib import Path

from . import config

PORTAS = range(8765, 8785)
SEM_JANELA, NUNCA_ABRIU = float(os.environ.get("KUROKO_FECHAR_APOS", "15")), 300          # s de espera até encerrar


def _registro():
    """Sem terminal (pythonw), print e erros vão para um arquivo."""
    if sys.stdout is None or sys.stderr is None:
        f = config.pasta_config() / "kuroko.log"
        grande = f.exists() and f.stat().st_size > 1_000_000
        sys.stdout = sys.stderr = open(f, "w" if grande else "a", encoding="utf-8", errors="replace", buffering=1)


def _navegador():
    if b := os.environ.get("KUROKO_NAVEGADOR"):
        return b
    if os.name == "nt":
        for prog in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
                p = Path(os.environ.get(base) or "/nada") / prog
                if p.exists():
                    return str(p)
        return None
    return next(filter(None, map(shutil.which, ("google-chrome", "chromium", "microsoft-edge"))), None)


def abrir(url):
    b = _navegador()
    if b:
        try:
            subprocess.Popen([b, f"--app={url}", "--window-size=1440,900", "--no-first-run", "--no-default-browser-check"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError as e:
            print(f"[janela] {b} não abriu: {e}")
    webbrowser.open(url)


def _pedir(porta, caminho, metodo="GET"):
    r = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", method=metodo)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=3) as f:      # nunca por proxy
        return json.loads(f.read())


def _e_kuroko(porta):
    try:
        return "kuroko" in _pedir(porta, "/api/app")
    except (OSError, ValueError, TypeError):
        return False


def _lugar():
    """(porta, soquete). Sem soquete: o Kuroko já está ligado nessa porta."""
    for porta in PORTAS:
        for _ in range(8):                      # ocupada: pode ser outro Kuroko ainda subindo
            s = socket.socket()
            try:
                s.bind(("127.0.0.1", porta)); return porta, s
            except OSError:
                s.close()
            if _e_kuroko(porta):
                return porta, None
            time.sleep(.4)
    raise SystemExit("não achei uma porta livre para o Kuroko")


def _vigiar(srv, vivos, ocupado):
    """Encerra quando não há janela aberta nem trabalho em andamento."""
    visto, desde = False, None
    while not srv.should_exit:
        time.sleep(.5)
        if vivos["n"]:
            visto, desde = True, None
        elif ocupado():
            desde = None
        else:
            desde = desde or time.monotonic()
            if time.monotonic() - desde > (SEM_JANELA if visto else NUNCA_ABRIU):
                srv.should_exit = True


def main():
    _registro(); config.terminal_utf8()
    porta, s = _lugar()
    if s is None:
        _pedir(porta, "/api/janela", "POST"); return
    import uvicorn
    from . import app as a, fila
    a.PORTA["n"] = porta; a.VIVOS["janela"] = True; fila.restaurar()
    srv = uvicorn.Server(uvicorn.Config(a.app, log_level="warning", timeout_graceful_shutdown=2))

    def ocupado():
        return any(j.estado in fila.ATIVOS for j in list(fila.JOBS.values())) or fila.ESTUDIO.vez.locked() or a.JAPONES["estado"] == "instalando"

    def ao_subir():
        while not srv.started and not srv.should_exit:
            time.sleep(.05)
        abrir(f"http://localhost:{porta}/"); _vigiar(srv, a.VIVOS, ocupado)
    threading.Thread(target=ao_subir, daemon=True).start()
    print(f"[janela] {time.strftime('%Y-%m-%d %H:%M:%S')} Kuroko {config.versao()} na porta {porta}")
    srv.run(sockets=[s])
    fila.OPERARIO.desligar(); fila.ESTUDIO.desligar(calma=True)
    print("[janela] encerrado")


if __name__ == "__main__":
    main()
