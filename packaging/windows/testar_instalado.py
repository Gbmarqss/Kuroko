"""Confere o Kuroko já instalado, pelo mesmo caminho do atalho: abre a janela, minimiza, volta, mede e encerra ao fechar.

    python packaging/windows/testar_instalado.py "%LOCALAPPDATA%\\Programs\\Kuroko"
"""
import ctypes, json, os, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

app = Path(sys.argv[1]); pyw = app / "python" / "pythonw.exe"


def pedir(caminho, metodo="GET", corpo=None):
    r = urllib.request.Request("http://127.0.0.1:8765" + caminho, method=metodo, data=json.dumps(corpo).encode() if corpo else None, headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=300).read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"FALHOU: {metodo} {caminho}: {e.code} {e.read().decode('utf-8', 'replace')[:2000]}\n{registro()}")


def registro():
    log = Path(os.environ["APPDATA"]) / "kuroko" / "kuroko.log"
    return log.read_text(encoding="utf-8", errors="replace")[-4000:] if log.exists() else "sem registro"


def esperar(oque, fn, s):
    ini = time.time()
    while time.time() - ini < s:
        try:
            if v := fn():
                print(f"ok: {oque} ({time.time() - ini:.1f} s)", flush=True); return v
        except OSError:
            pass
        time.sleep(.5)
    raise SystemExit(f"FALHOU: {oque}\n{registro()}")


u = ctypes.windll.user32; u.FindWindowW.restype = ctypes.c_void_p


def janela():
    return u.FindWindowW(None, "Kuroko")


def foto(nome):
    subprocess.run([str(app / "python" / "python.exe"), "-c", "import sys; from PIL import ImageGrab; ImageGrab.grab().save(sys.argv[1])", nome], check=True)


def tempo(caminho):
    ini = time.perf_counter(); pedir(caminho); return round((time.perf_counter() - ini) * 1000)


p = subprocess.Popen([str(pyw), "-m", "kuroko.janela"], cwd=app)
sobre = esperar("o servidor responde", lambda: pedir("/api/app"), 90); print(sobre); assert sobre["janela"]
esperar("a janela está aberta e dá sinal", lambda: pedir("/api/app")["vivos"], 60)
esperar("a janela é do próprio Kuroko (WebView2)", lambda: "janela pronta" in registro(), 60); time.sleep(4); foto("janela.png")
print("ms de /api/sistema:", [tempo("/api/sistema") for _ in range(5)], "conferindo:", tempo("/api/sistema?conferir=true"))
assert max(tempo("/api/sistema") for _ in range(5)) < 300, "voltar para Início ou para a obra não pode esperar"
h = ctypes.c_void_p(janela()); u.ShowWindow(h, 6); esperar("minimiza", lambda: u.IsIconic(h), 10); time.sleep(1)
ini = time.perf_counter(); u.ShowWindow(h, 9); u.UpdateWindow(h); print(f"voltar de minimizada: {(time.perf_counter() - ini) * 1000:.0f} ms"); time.sleep(1); foto("voltou.png")
u.ShowWindow(h, 6); time.sleep(1)
assert subprocess.run([str(pyw), "-m", "kuroko.janela"], cwd=app, timeout=60).returncode == 0
esperar("segundo clique no atalho traz a mesma janela", lambda: not u.IsIconic(h) and janela() == h.value, 15); assert pedir("/api/app")["vivos"] == 1
assert registro().count("janela pronta") == 1, "abriu outra janela"; u.GetForegroundWindow.restype = ctypes.c_void_p; print("na frente:", u.GetForegroundWindow() == h.value)
m = pedir("/api/medir", "POST"); print("velocidade:", m); assert any(x["id"] == "cpu" and x["ms"] for x in m)      # processo do editor + modelo + ONNX
u.PostMessageW(h, 0x10, 0, 0)                                                                                     # o X da janela
esperar("encerra sozinho ao fechar a janela", lambda: p.poll() is not None, 90); assert p.returncode == 0
print(registro())
