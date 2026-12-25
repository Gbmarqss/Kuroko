"""Contas de caixas [x0, y0, x1, y1], sem dependências pesadas (a interface também usa)."""


def inside(inner, outer, tol=0.7):
    x0, y0, x1, y1 = inner; X0, Y0, X1, Y1 = outer
    iw = max(0, min(x1, X1) - max(x0, X0)); ih = max(0, min(y1, Y1) - max(y0, Y0))
    return iw * ih >= tol * (x1 - x0) * (y1 - y0)


def reading_order(items, page_w, rtl=True):
    """Mangá: faixas de cima para baixo; dentro da faixa, direita -> esquerda."""
    items = sorted(items, key=lambda d: d["box"][1])
    bands = []
    for d in items:
        y0, y1 = d["box"][1], d["box"][3]
        for b in bands:
            if y0 < b["y1"] - 0.3 * (y1 - y0):
                b["items"].append(d); b["y1"] = max(b["y1"], y1); break
        else:
            bands.append({"y1": y1, "items": [d]})
    out = []
    for b in bands:
        out += sorted(b["items"], key=lambda d: -d["box"][2] if rtl else d["box"][0])
    return out
