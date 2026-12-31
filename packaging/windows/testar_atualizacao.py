"""Atualiza o Kuroko instalado pelo caminho de verdade (consultar, baixar, conferir, trocar, reabrir), com um GitHub de mentira.

    python packaging/windows/testar_atualizacao.py PASTA_DO_PROGRAMA INSTALADOR
"""
import ctypes, functools, hashlib, http.server, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path

app, inst = Path(sys.argv[1]), Path(sys.argv[2]); pyw = app / "python" / "pythonw.exe"; cfg = Path(os.environ["APPDATA"]) / "kuroko"
nome = "Kuroko-9.9.9-instalador.exe"; site = Path(tempfile.mkdtemp()); shutil.copy2(inst, site / nome)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))); url = f"http://127.0.0.1:{srv.server_port}/"
threading.Thread(target=srv.serve_forever, daemon=True).start()
(site / "latest").write_text(json.dumps({"tag_name": "v9.9.9", "body": "* Teste", "assets": [
    {"name": nome, "size": inst.stat().st_size, "browser_download_url": url + nome, "digest": "sha256:" + hashlib.sha256(inst.read_bytes()).hexdigest()}]}), encoding="utf-8")
marca = app / "python" / "marca-da-versao-velha.txt"; marca.write_text("x")
u = ctypes.windll.user32; u.FindWindowW.restype = ctypes.c_void_p


def pedir(caminho, metodo="GET"):
    try:
        return json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765" + caminho, method=metodo), timeout=60).read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"FALHOU: {metodo} {caminho}: {e.code} {e.read().decode('utf-8', 'replace')}\n{registros()}")


def registros():
    return "\n".join(f.read_text(encoding="utf-8", errors="replace")[-5000:] for f in (cfg / "kuroko.log", cfg / "atualizacao" / "instalar.log") if f.exists())


def esperar(oque, fn, s):
    ini = time.time()
    while time.time() - ini < s:
        try:
            if v := fn():
                print(f"ok: {oque} ({time.time() - ini:.1f} s)", flush=True); return v
        except OSError:
            pass
        time.sleep(.5)
    raise SystemExit(f"FALHOU: {oque}\n{registros()}")


p = subprocess.Popen([str(pyw), "-c", f"from kuroko import atualizar as a, janela; a.API, a.BAIXAR = {url + 'latest'!r}, {url!r}; janela.main()"], cwd=app)
esperar("abre a versão velha", lambda: pedir("/api/app")["vivos"], 90)
v = pedir("/api/atualizacao?agora=true"); assert v["nova"] == "9.9.9" and v["sozinho"], v
pedir("/api/atualizacao/baixar", "POST"); esperar("baixa e confere", lambda: pedir("/api/atualizacao")["estado"] == "pronta", 120)
pedir("/api/atualizacao/instalar", "POST"); esperar("a versão velha fecha", lambda: p.poll() is not None, 60)
esperar("o Kuroko abre de novo sozinho", lambda: pedir("/api/app")["vivos"], 300); assert not marca.exists(), "a pasta velha não foi trocada"
esperar("apaga o instalador usado", lambda: not list((cfg / "atualizacao").glob("*.exe")), 30)
esperar("fecha pela janela", lambda: (u.PostMessageW(ctypes.c_void_p(u.FindWindowW(None, "Kuroko")), 0x10, 0, 0), time.sleep(20), not u.FindWindowW(None, "Kuroko"))[2], 60)
esperar("encerra", lambda: not subprocess.run(["powershell", "-Command", f"Get-Process python,pythonw -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}*' }}"], capture_output=True, text=True).stdout.strip(), 60)
