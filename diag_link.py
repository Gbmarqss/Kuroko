import os, subprocess, sys
base = [sys.executable, "-c"]; cheio = {**os.environ}
prep = "from huggingface_hub import hf_hub_download as h; import os; p=h('ogkalu/comic-text-and-bubble-detector','detector.onnx'); print(p, 'ATALHO' if os.path.islink(p) else 'arquivo')"
velho = "import sys,onnxruntime as o; from huggingface_hub import hf_hub_download as h; p=h('ogkalu/comic-text-and-bubble-detector','detector.onnx'); o.InferenceSession(p, providers=['CPUExecutionProvider']); print('VELHO abriu')"
novo = "from kuroko.detect import _onnx; print('NOVO', _onnx().provider)"
def roda(t, c):
    r = subprocess.run([*base, c], capture_output=True, text=True, encoding="utf-8", errors="replace"); print("##", t, r.returncode, (r.stdout.strip() + " || " + r.stderr.strip()[-600:]).replace("\n", " / "), flush=True)
roda("baixar", prep); roda("velho com atalho aceito", velho)
print(subprocess.run("fsutil behavior set SymlinkEvaluation L2L:0 & fsutil behavior query SymlinkEvaluation", shell=True, capture_output=True, text=True).stdout)
roda("velho com atalho recusado", velho); roda("novo com atalho recusado", novo); roda("novo de novo", novo)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "manga-ocr>=0.1.14"], check=True)
subprocess.run("fsutil behavior set SymlinkEvaluation L2L:1", shell=True)
os.environ.pop("HF_HUB_DISABLE_SYMLINKS", None)
roda("baixar manga-ocr com atalhos", "from huggingface_hub import snapshot_download as s; import os; p=s('kha-white/manga-ocr-base'); print([f for f in os.listdir(p) if os.path.islink(os.path.join(p,f))])")
subprocess.run("fsutil behavior set SymlinkEvaluation L2L:0", shell=True)
roda("japones com atalho recusado", "from kuroko.ocr_ja import _get; print('JA', type(_get()).__name__)")
roda("limpeza", "from kuroko.render import _lama; print('LAMA', _lama().provider)")
