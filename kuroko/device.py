"""Escolha de onde cada modelo ONNX roda (GPU ou CPU), com volta automática para a CPU.

MANGA_DEVICE:
    auto    (padrão) usa a melhor aceleração instalada e cai para a CPU se não houver ou se falhar
    cuda    placa NVIDIA (pacote onnxruntime-gpu)
    dml     DirectML no Windows: qualquer placa DirectX 12, inclusive AMD, Intel e integradas (onnxruntime-directml)
    coreml  Mac com Apple Silicon (já vem no onnxruntime do Mac)
    rocm    AMD no Linux (onnxruntime-rocm)
    cpu     força a CPU

Diagnóstico: python -m kuroko.device
"""
import os, sys, time

PROVEDORES = {  # MANGA_DEVICE -> provider do ONNX Runtime, em ordem de preferência no modo auto
    "cuda": "CUDAExecutionProvider",
    "rocm": "ROCMExecutionProvider",
    "dml": "DmlExecutionProvider",
    "coreml": "CoreMLExecutionProvider",
}
NOME = {"CUDAExecutionProvider": "GPU NVIDIA (CUDA)", "ROCMExecutionProvider": "GPU AMD (ROCm)",
        "DmlExecutionProvider": "GPU (DirectML)", "CoreMLExecutionProvider": "Apple (CoreML)",
        "CPUExecutionProvider": "CPU"}
CURTO = {"CUDAExecutionProvider": "cuda", "ROCMExecutionProvider": "rocm", "DmlExecutionProvider": "dml",
         "CoreMLExecutionProvider": "coreml", "CPUExecutionProvider": "cpu"}
CPU = "CPUExecutionProvider"
USO = {}       # etapa -> provider que está rodando de fato (vai para as métricas)
AVISOS = []    # quedas para a CPU, mostradas no resumo


def pedido():
    return os.environ.get("MANGA_DEVICE", "auto").strip().lower()


def disponiveis():
    try:
        import onnxruntime as ort
        return ort.get_available_providers()
    except Exception:
        return [CPU]


def candidatos():
    """Lista de providers a tentar, do preferido para a CPU."""
    want, have = pedido(), disponiveis()
    if want == "cpu":
        return [CPU]
    if want in PROVEDORES:
        p = PROVEDORES[want]
        if p not in have:
            _avisa(f"MANGA_DEVICE={want}, mas este ONNX Runtime não tem {p}; usando CPU "
                   f"(instale {_pacote(p)})")
            return [CPU]
        return [p, CPU]
    return [p for p in PROVEDORES.values() if p in have] + [CPU]


def _pacote(p):
    return {"CUDAExecutionProvider": "onnxruntime-gpu", "DmlExecutionProvider": "onnxruntime-directml",
            "ROCMExecutionProvider": "onnxruntime-rocm"}.get(p, "onnxruntime")


def _avisa(msg):
    if msg not in AVISOS:
        AVISOS.append(msg)
        print(f"[dispositivo] {msg}", file=sys.stderr)


class Sessao:
    """InferenceSession que, se a GPU falhar ao carregar ou ao rodar, avisa e refaz na CPU (sem travar o lote)."""

    def __init__(self, caminho, etapa):
        import onnxruntime as ort
        self.ort, self.caminho, self.etapa = ort, caminho, etapa
        self.s = None
        for p in candidatos():
            try:
                provs = [p] if p == CPU else [p, CPU]
                s = ort.InferenceSession(caminho, sess_options=self._opts(p), providers=provs)
                if s.get_providers()[0] != p:  # o ORT às vezes ignora o provider em silêncio
                    raise RuntimeError(f"{p} não pôde ser ativado")
                self.s = s
                break
            except Exception as e:
                if p == CPU:
                    raise
                _avisa(f"{etapa}: {NOME.get(p, p)} falhou ao carregar ({str(e)[:120]}); usando CPU")
        USO[etapa] = self.provider

    def _opts(self, p=CPU):
        o = self.ort.SessionOptions()
        o.log_severity_level = 3
        if p == "DmlExecutionProvider":  # exigido pelo DirectML
            o.enable_mem_pattern = False
            o.execution_mode = self.ort.ExecutionMode.ORT_SEQUENTIAL
        return o

    @property
    def provider(self):
        return self.s.get_providers()[0]

    def get_inputs(self):
        return self.s.get_inputs()

    def run(self, saidas, entradas):
        try:
            return self.s.run(saidas, entradas)
        except Exception as e:
            if self.provider == CPU:
                raise
            _avisa(f"{self.etapa}: {NOME.get(self.provider, self.provider)} falhou ao rodar "
                   f"({str(e)[:120]}); refazendo na CPU")
            self.s = self.ort.InferenceSession(self.caminho, sess_options=self._opts(), providers=[CPU])
            USO[self.etapa] = CPU
            return self.s.run(saidas, entradas)


def resumo():
    """Ex.: 'deteccao GPU (DirectML) · limpeza CPU · OCR CPU'."""
    partes = [f"{k} {NOME.get(v, v)}" for k, v in USO.items()]
    return " · ".join(partes + ["OCR CPU"]) if partes else "CPU"


def usa_gpu():
    return any(v != CPU for v in USO.values())


def principal():
    """Rótulo curto para o CSV: o provider mais rápido em uso ('cuda', 'dml', ..., 'cpu')."""
    for p in PROVEDORES.values():
        if p in USO.values():
            return CURTO[p]
    return "cpu"


def medir():
    """[(provider, ms por página ou None)] da detecção em cada opção instalada, numa página de teste."""
    from PIL import Image, ImageDraw
    from . import detect
    img = Image.new("RGB", (1200, 1700), "white"); d = ImageDraw.Draw(img); out = []; antes = os.environ.get("MANGA_DEVICE")
    for i in range(4):
        d.ellipse((100, 100 + i * 380, 700, 400 + i * 380), outline="black", width=4)
        d.text((250, 230 + i * 380), "HELLO THERE!", fill="black")
    try:
        for p in [p for p in PROVEDORES.values() if p in disponiveis()] + [CPU]:
            os.environ["MANGA_DEVICE"] = CURTO[p]; detect._sess = None
            try:
                detect.detect(img)                      # aquece
                t = time.time()
                for _ in range(3):
                    detect.detect(img)
                out.append((p, (time.time() - t) / 3 * 1000 if USO.get("deteccao") == p else None))
            except Exception as e:
                _avisa(f"{NOME.get(p, p)}: falhou ({str(e)[:150]})"); out.append((p, None))
    finally:
        detect._sess = None
        os.environ.pop("MANGA_DEVICE", None) if antes is None else os.environ.update(MANGA_DEVICE=antes)
    return out


def _diagnostico():
    from .config import terminal_utf8
    terminal_utf8()
    print(f"MANGA_DEVICE={pedido()}")
    print("Providers do ONNX Runtime instalados:", ", ".join(NOME.get(p, p) for p in disponiveis()))
    print("Ordem que o Kuroko vai tentar:", " → ".join(NOME.get(p, p) for p in candidatos()))
    for p, ms in medir():
        print(f"  detecção em {NOME.get(p, p)}: " + (f"{ms:.0f} ms por página" if ms else "não funcionou"))
    for a in AVISOS:
        print("  aviso:", a)


if __name__ == "__main__":
    from kuroko import device as _dv  # o módulo "de verdade", que os modelos usam (não o __main__)
    _dv._diagnostico()
