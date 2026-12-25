"""Etapas 3-5: detecção + ordem de leitura + OCR. Gera work/<pagina>.json para a etapa de IA."""
import json, sys
from pathlib import Path
from PIL import Image
from .detect import detect
from .documento import abrir_rgb, gravar
from .geometria import inside, reading_order
from .ocr import ocr_crop, ocr_best, suspicious
from .sfx import find_small_sfx
from .ocr_ja import ocr_crop_ja
from .ocr_ko import ocr_crop_ko
from .lang import is_ja, is_ko, sem_latim, asiaticos, src, rtl
import os

SFX_PASS = os.environ.get("MANGA_SFX_PASS", "1") != "0"

def dedupe(texts):
    """Remove caixas de texto quase contidas em outra maior (o detector às vezes duplica)."""
    texts = sorted(texts, key=lambda d: -(d["box"][2]-d["box"][0])*(d["box"][3]-d["box"][1]))
    keep = []
    for d in texts:
        if not any(inside(d["box"], k["box"], 0.8) for k in keep):
            keep.append(d)
    return keep

def _verified(r):
    """Confirma detecção fraca: o OCR precisa ler palavra real (>=3 letras, confiança boa)."""
    import re
    if sem_latim():
        return asiaticos(r["text"]) >= 2 and r["conf"] >= (0.6 if is_ko() else 0)
    good = [s for s in r["segments"] if s["conf"] >= 0.6 and len(re.sub(r"[^A-Za-z]", "", s["text"])) >= 3]
    return bool(good)

def ler_texto(img, box, pad=4):
    """OCR de uma caixa, com o leitor do idioma do capítulo. {"text", "conf", "flags", "segments"}"""
    x0, y0, x1, y1 = box; cx0, cy0 = max(0, x0-pad), max(0, y0-pad)
    crop = img.crop((cx0, cy0, min(img.width, x1+pad), min(img.height, y1+pad)))
    if is_ja():
        return ocr_crop_ja(crop, (cx0, cy0))
    if is_ko():
        return ocr_crop_ko(crop, (cx0, cy0))
    r = ocr_crop(crop, (cx0, cy0))
    return ocr_best(crop, (cx0, cy0), first=r) if suspicious(r) else r

def process_page(path: Path, workdir: Path):
    img = abrir_rgb(path)
    dets = detect(img, threshold=0.2)
    bubbles_all = dets
    bubbles = [d for d in dets if d["label"] == "bubble" and d["score"] >= 0.4]
    texts = dedupe([d for d in dets if d["label"] != "bubble"])
    items = []
    for d in reading_order(texts, img.width, rtl=rtl()):
        r = ler_texto(img, d["box"])
        if d["score"] < 0.4 and not _verified(r):
            continue  # detecção fraca que o OCR não confirmou = ruído
        bub = next((b["box"] for b in bubbles if inside(d["box"], b["box"])), None)
        items.append({"id": len(items) + 1, "kind": d["label"], "box": d["box"], "bubble": bub,
                      "det_score": d["score"], **{"ocr": r["text"], "ocr_conf": r["conf"], "flags": r["flags"], "segments": r["segments"]}, "refined": True})
    data = {"page": path.stem, "size": img.size, "lang": src(), "items": items, "n_bubbles": len(bubbles)}
    sfx_pass(data, img)
    gravar(workdir / f"{path.stem}.json", json.dumps(data, ensure_ascii=False, indent=1))
    return data

if __name__ == "__main__":
    src, work = Path(sys.argv[1]), Path(sys.argv[2]); work.mkdir(exist_ok=True)
    for p in sorted(src.glob("*.png")):
        d = process_page(p, work)
        for it in d["items"]:
            print(p.stem, it["id"], it["kind"], repr(it["ocr"]), it["ocr_conf"], it["flags"])


def sfx_pass(data, img, extra_boxes=()):
    """2ª passada para SFX pequeno/inclinado/contornado. Itens novos entram no fim (ids novos),
    para não invalidar traduções já feitas. O que o detector vê mas o OCR não lê vira
    'sfx_suspeitos' (sai em laranja no PDF de prova, sem gastar IA)."""
    data["sfx_checked"] = True
    if not SFX_PASS or sem_latim():     # 2ª passada procura letras latinas; em japonês e coreano não se aplica
        data.setdefault("sfx_suspeitos", [])
        return 0
    found = find_small_sfx(img, [it["box"] for it in data["items"]] + list(extra_boxes))
    nid = max([it["id"] for it in data["items"]], default=0)
    data["sfx_suspeitos"] = []
    for f in found:
        if not f["ocr"]["text"]:
            data["sfx_suspeitos"].append({"box": f["box"], "det_score": f["score"]}); continue
        nid += 1; r = f["ocr"]
        data["items"].append({"id": nid, "kind": "text_free", "box": f["box"], "bubble": None,
                              "det_score": f["score"], "ocr": r["text"], "ocr_conf": r["conf"],
                              "flags": r.get("flags", []), "segments": r.get("segments", []),
                              "refined": True, "sfx_pass": True})
        print(f'[sfx] {data["page"]}#{nid}: {r["text"]!r} ({r["conf"]})', flush=True)
    return len(found)


def refine_page(data, img, workdir: Path):
    """Para capítulos extraídos antes do multi-leitura: refaz só os itens suspeitos."""
    changed = False
    if not data.get("sfx_checked"):
        sfx_pass(data, img); changed = True
    for it in data["items"]:
        if it.get("refined") or sem_latim():
            continue
        it["refined"] = True; changed = True
        r = {"text": it["ocr"], "conf": it["ocr_conf"], "flags": it["flags"], "segments": it["segments"]}
        if not suspicious(r):
            continue
        x0, y0, x1, y1 = it["box"]; pad = 4
        cx0, cy0 = max(0, x0 - pad), max(0, y0 - pad)
        b = ocr_best(img.crop((cx0, cy0, min(img.width, x1 + pad), min(img.height, y1 + pad))), (cx0, cy0), first=r)
        if b is not r:
            it.update({"ocr": b["text"], "ocr_conf": b["conf"], "flags": b["flags"], "segments": b["segments"]})
    if changed:
        gravar(workdir / f'{data["page"]}.json', json.dumps(data, ensure_ascii=False, indent=1))
    return data
