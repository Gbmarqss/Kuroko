"""Etapa 3: detecção de balões (bubble), texto no balão (text_bubble) e texto livre (text_free).

Roda o RT-DETR-v2 em ONNX (o próprio repositório do modelo publica o detector.onnx), então não precisa
de torch. Usa a GPU quando há (CUDA, DirectML, CoreML, ROCm) e volta para a CPU se ela falhar: ver device.py.
MANGA_DETECTOR=torch usa a versão PyTorch antiga (precisa de torch e transformers instalados).
"""
import os
import numpy as np
from PIL import Image

MODEL = "ogkalu/comic-text-and-bubble-detector"
ARQUIVO = "detector.onnx"        # fp32: igual ao PyTorch em 127 de 129 caixas no teste; o int8 erra mais
LABELS = {0: "bubble", 1: "text_bubble", 2: "text_free"}
LADO = 640
_sess = None
_torch = None


def _onnx():
    global _sess
    if _sess is None:
        from huggingface_hub import hf_hub_download
        from .device import Sessao
        _sess = Sessao(hf_hub_download(MODEL, ARQUIVO), "deteccao")
    return _sess


def _prep(img):
    x = np.asarray(img.convert("RGB").resize((LADO, LADO), Image.BILINEAR), dtype=np.float32) / 255.0
    return x.transpose(2, 0, 1)[None]


def detect(img: Image.Image, threshold=0.4):
    if os.environ.get("MANGA_DETECTOR", "onnx") == "torch":
        return _detect_torch(img, threshold)
    labels, boxes, scores = _onnx().run(None, {
        "images": _prep(img), "orig_target_sizes": np.array([[img.width, img.height]], dtype=np.int64)})
    dets = []
    for l, b, s in zip(labels[0], boxes[0], scores[0]):
        if s < threshold:
            continue
        x0, y0, x1, y1 = [int(round(float(v))) for v in b]
        dets.append({"label": LABELS.get(int(l), str(int(l))), "score": round(float(s), 3),
                     "box": [max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)]})
    dets.sort(key=lambda d: -d["score"])
    return dets


def _detect_torch(img, threshold):
    global _torch
    import torch
    from transformers import AutoImageProcessor, AutoModelForObjectDetection
    from .metrics import device
    if _torch is None:
        _torch = (AutoImageProcessor.from_pretrained(MODEL),
                  AutoModelForObjectDetection.from_pretrained(MODEL).eval().to(device()))
    proc, model = _torch
    inputs = proc(images=img, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model(**inputs)
    res = proc.post_process_object_detection(out, target_sizes=[img.size[::-1]], threshold=threshold)[0]
    dets = []
    for s, l, b in zip(res["scores"], res["labels"], res["boxes"]):
        x0, y0, x1, y1 = [int(round(v)) for v in b.tolist()]
        dets.append({"label": model.config.id2label[int(l)], "score": round(float(s), 3),
                     "box": [max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)]})
    return dets
