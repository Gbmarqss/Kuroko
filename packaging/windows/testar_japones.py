"""Rode com o Python do Kuroko instalado: instala o leitor de japonês com o comando do botão e lê uma frase de verdade."""
import os, subprocess, sys
from pathlib import Path

from kuroko import config

base = Path(sys.executable).parent; tam = lambda p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 2**20
config.terminal_utf8(); antes = tam(base)
if subprocess.run(config.instalar_japones()).returncode:
    raise SystemExit("FALHOU: não instalou")
print(f"ok: o leitor de japonês ocupa {tam(base) - antes:.0f} MB", flush=True)

from PIL import Image, ImageDraw, ImageFont
fonte = next(f for n in ("msgothic.ttc", "YuGothM.ttc", "meiryo.ttc") if (f := Path(os.environ["WINDIR"]) / "Fonts" / n).exists())
img = Image.new("RGB", (420, 90), "white"); ImageDraw.Draw(img).text((20, 20), "待ってください", font=ImageFont.truetype(str(fonte), 48), fill="black")
modelos = Path.home() / ".cache" / "huggingface"; antes = tam(modelos)
from kuroko.ocr_ja import ocr_crop_ja
lido = ocr_crop_ja(img)["text"]; print("leu:", lido); print(f"ok: o modelo ocupa {tam(modelos) - antes:.0f} MB (0 = já estava guardado)")
if lido != "待ってください":
    raise SystemExit("FALHOU: leu errado")
import kuroko.app, onnxruntime, cv2
