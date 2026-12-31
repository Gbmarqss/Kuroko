"""Monta a pasta do Kuroko para Windows: Python oficial embutido + dependências + o próprio Kuroko.

    py -3.13 packaging/windows/montar.py            (no Windows; grava em build/windows/Kuroko)
    iscc packaging/windows/kuroko.iss               (gera o instalador em build/windows)

Nada é "congelado": é um Python normal, então os processos de tradução e o pip continuam funcionando.
"""
import hashlib, io, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

PYTHON = "3.13.16"
SHA256 = "97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297"
URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
DEST = RAIZ / "build" / "windows" / "Kuroko"
# bibliotecas do Visual C++ que o ONNX Runtime usa e o Python embutido não traz (Windows recém-instalado não tem)
VC = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def python_embutido(dest: Path):
    dados = urllib.request.urlopen(URL, timeout=120).read()
    if hashlib.sha256(dados).hexdigest() != SHA256:
        raise SystemExit("o Python baixado não confere com o esperado")
    zipfile.ZipFile(io.BytesIO(dados)).extractall(dest)
    [pth] = dest.glob("python*._pth")
    pth.write_text(f"{pth.stem}.zip\n.\nLib\\site-packages\nimport site\n", encoding="ascii")


def pacotes(dest: Path):
    site = dest / "Lib" / "site-packages"; pip = [sys.executable, "-m", "pip", "install", "--no-deps", "--disable-pip-version-check", "--target", str(site)]
    subprocess.run([*pip, "--only-binary=:all:", "--no-binary=proxy_tools", "-r", str(AQUI / "travado.txt")], check=True)
    subprocess.run([*pip, str(RAIZ)], check=True)
    shutil.rmtree(site / "bin", ignore_errors=True)                 # atalhos com o caminho da máquina que montou


def visual_c(dest: Path):
    base = Path(r"C:\Program Files\Microsoft Visual Studio"); [*pastas] = sorted(base.glob("*/*/VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT"))
    if not pastas:
        raise SystemExit("não achei as bibliotecas do Visual C++ (Visual Studio com o componente de C++)")
    for n in VC:
        shutil.copy2(pastas[-1] / n, dest / n)


def main():
    if sys.platform != "win32" or sys.version_info[:2] != tuple(map(int, PYTHON.split(".")[:2])):
        raise SystemExit(f"rode no Windows com o Python {PYTHON.rsplit('.', 1)[0]} (os pacotes têm de ser da mesma versão)")
    shutil.rmtree(DEST, ignore_errors=True); py = DEST / "python"; py.mkdir(parents=True)
    python_embutido(py); pacotes(py); visual_c(py)
    shutil.copy2(RAIZ / "LICENSE", DEST / "LICENSE.txt"); shutil.copy2(RAIZ / "kuroko" / "web" / "icone.ico", DEST / "kuroko.ico")
    v = subprocess.run([str(py / "python.exe"), "-c", "import onnxruntime, cv2, rapidocr, uharfbuzz, freetype, cryptography.hazmat.primitives.asymmetric.ed25519, kuroko.app, kuroko.config as c, webview.platforms.winforms; print(c.versao())"],
                       check=True, capture_output=True, text=True, cwd=DEST).stdout.split()[-1]
    (DEST.parent / "versao.iss").write_text(f'#define Versao "{v}"\n', encoding="ascii")
    print(f"Kuroko {v} em {DEST}: {sum(f.stat().st_size for f in DEST.rglob('*') if f.is_file()) / 2**20:.0f} MB")


if __name__ == "__main__":
    main()
