"""Etapa 10: checagem final automática (sem IA). Marca para revisão humana:
- texto que não coube nem na versão curta;
- fonte muito menor que a original (ilegível);
- textos traduzidos que se sobrepõem;
- texto que saiu da página."""
from .edicao import rotulo


def _overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def check_page(img, placed):
    issues = []
    rects = []
    for it, info in placed:
        tag = f'#{rotulo(it["id"])}'
        if not info.get("fit"):
            issues.append(f"{tag}: não coube nem na versão curta"); continue
        if info.get("size") and info.get("max_size") and info["size"] < 0.55 * info["max_size"]:
            issues.append(f'{tag}: fonte {info["size"]}px, bem menor que a original (~{info["max_size"]}px)')
        r = info.get("rect")
        if r:
            if r[0] < 0 or r[1] < 0 or r[2] > img.width or r[3] > img.height:
                issues.append(f"{tag}: texto saiu da página")
            for jt, q in rects:
                if _overlap(r, q) > 0.15 * min((r[2] - r[0]) * (r[3] - r[1]), (q[2] - q[0]) * (q[3] - q[1])):
                    issues.append(f"{tag}: sobrepõe o texto {jt}")
            rects.append((tag, r))
    return issues
