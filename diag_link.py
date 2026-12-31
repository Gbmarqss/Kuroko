import os, shutil, subprocess, sys
from pathlib import Path
velho = "import onnxruntime as o; from huggingface_hub import hf_hub_download as h; p=h('ogkalu/comic-text-and-bubble-detector','detector.onnx'); o.InferenceSession(p, providers=['CPUExecutionProvider']); print('abriu')"
P = Path.home() / ".cache/huggingface/hub/models--ogkalu--comic-text-and-bubble-detector"
def roda(t, **e):
    r = subprocess.run([sys.executable, "-c", velho], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, **e}); print("##", t, r.returncode, (r.stdout.strip() + " || " + r.stderr.strip()[-160:]).replace("\n", " / "), flush=True)
roda("baixar"); subprocess.run("fsutil behavior set SymlinkEvaluation L2L:0", shell=True)
roda("recusado"); shutil.rmtree(P); roda("so apagar a pasta"); shutil.rmtree(P, ignore_errors=True); print("sobrou", P.exists()); roda("apagar e variavel", HF_HUB_DISABLE_SYMLINKS="1"); roda("de novo", HF_HUB_DISABLE_SYMLINKS="1")
