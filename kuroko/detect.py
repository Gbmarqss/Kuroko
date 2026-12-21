"""Etapa 3: detecção de balões (bubble), texto no balão (text_bubble) e texto livre (text_free)."""
import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForObjectDetection

MODEL = "ogkalu/comic-text-and-bubble-detector"
_proc = _model = None

def _load():
    global _proc, _model
    if _model is None:
        _proc = AutoImageProcessor.from_pretrained(MODEL)
        from .metrics import device
        _model = AutoModelForObjectDetection.from_pretrained(MODEL).eval().to(device())
    return _proc, _model

def detect(img: Image.Image, threshold=0.4):
    proc, model = _load()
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
