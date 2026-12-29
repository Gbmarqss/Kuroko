"""PDF de prova: original | tradução lado a lado, com os itens marcados para revisão
circulados em vermelho (o revisor vai direto ao que importa)."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from . import edicao, revisao
from .lang import dst_label


def proof_pdf(input_dir: Path, work_dir: Path, output_dir: Path, report_path: Path, dest: Path, title="", idioma=None):
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    flagged, qa = {}, {}
    for r in rep["items"]:
        if "qa" in r:
            qa.setdefault(r["page"], []).append(r["qa"])
        elif r.get("review"):
            flagged.setdefault(r["page"], []).append(r)
    sheets = []; ed = revisao.ler(work_dir)
    font = ImageFont.load_default(size=22)
    for out in sorted(output_dir.glob("*.png")):
        page = out.stem
        a = Image.open(input_dir / out.name).convert("RGB"); b = Image.open(out).convert("RGB")
        pj = edicao.pagina(work_dir, page, ed)
        items = {it["id"]: it for it in pj["items"]}
        d = ImageDraw.Draw(b)
        for sx in pj.get("sfx_suspeitos", []):      # detector viu texto, OCR não leu: conferir no olho
            x0, y0, x1, y1 = sx["box"]
            d.rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], outline=(240, 140, 0), width=4)
            d.text((x0, max(0, y0 - 26)), "SFX? não lido", fill=(240, 140, 0), font=font, stroke_width=3, stroke_fill="white")
        for r in flagged.get(page, []):
            x0, y0, x1, y1 = r.get("rect") if edicao.mexida(ed, page, r["id"]) and r.get("rect") else items[r["id"]].get("bubble") or items[r["id"]]["box"]
            d.rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], outline=(230, 30, 30), width=5)
            why = "; ".join(r.get("lint") or []) or ("não coube" if not r.get("fit") else f"conf {r.get('confidence')}")
            d.text((x0, max(0, y0 - 28)), f"#{edicao.rotulo(r['id'])} {why}"[:60], fill=(230, 30, 30), font=font,
                   stroke_width=3, stroke_fill="white")
        W = a.width + b.width + 30; H = max(a.height, b.height) + 60
        s = Image.new("RGB", (W, H), "white"); s.paste(a, (0, 60)); s.paste(b, (a.width + 30, 60))
        hd = ImageDraw.Draw(s)
        hd.text((10, 15), f"{title}  ·  página {page}  ·  original | {idioma or dst_label()}  ·  "
                f"{len(flagged.get(page, []))} p/ revisar, {len(pj.get('sfx_suspeitos', []))} SFX não lidos", fill="black", font=font)
        for k, q in enumerate(qa.get(page, [])[:3]):
            hd.text((W // 2, 10 + k * 16), f"QA: {q}"[:90], fill=(230, 30, 30), font=ImageFont.load_default(size=14))
        s.thumbnail((2000, 2000))
        sheets.append(s)
    if sheets:
        sheets[0].save(dest, save_all=True, append_images=sheets[1:], resolution=110, quality=80)
    return dest
