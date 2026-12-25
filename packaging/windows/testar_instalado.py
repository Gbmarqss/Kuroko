"""Confere o Kuroko já instalado, pelo mesmo caminho do atalho: abre o Edge, traz o sinal da janela e encerra ao fechar.

    python packaging/windows/testar_instalado.py "%LOCALAPPDATA%\\Programs\\Kuroko"
"""
import json, os, subprocess, sys, time, urllib.error, urllib.request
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


p = subprocess.Popen([str(pyw), "-m", "kuroko.janela"], cwd=app)
sobre = esperar("o servidor responde", lambda: pedir("/api/app"), 90); print(sobre); assert sobre["janela"]
esperar("a janela do Edge está aberta e dá sinal", lambda: pedir("/api/app")["vivos"], 60)
m = pedir("/api/medir", "POST"); print("velocidade:", m); assert any(x["id"] == "cpu" and x["ms"] for x in m)      # processo do editor + modelo + ONNX
assert subprocess.run([str(pyw), "-m", "kuroko.janela"], cwd=app, timeout=60).returncode == 0; print("ok: segundo clique no atalho não abre outro servidor")
subprocess.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True)
esperar("encerra sozinho ao fechar a janela", lambda: p.poll() is not None, 90); assert p.returncode == 0
sobra = subprocess.run(["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/V"], capture_output=True, text=True, errors="replace").stdout
print(sobra)
