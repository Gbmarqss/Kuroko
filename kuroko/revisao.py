"""Edições humanas de um capítulo (o que o editor da interface grava): work/revisao.json

{
 "itens": {"001#3": {"translation": "...", "short": "...", "action": "translate"|"keep",
                     "ocr_fixed": "...", "font": "Bangers-Regular.ttf", "estado": "rascunho"|"traduzido"|"revisado"|"aprovado",
                     "nota": "...", "comentarios": [{"autor": "...", "texto": "...", "quando": "..."}]}},
 "qc": [{"id": 1, "page": "001", "x": 40.5, "y": 12.0, "categoria": "texto", "gravidade": "media",
         "texto": "...", "estado": "aberto"|"corrigido"|"verificado"}],
 "paginas": {"001": {"aprovada": true}},
 "historico": [{"quando": "...", "chave": "001#3", "campo": "translation", "antes": "...", "depois": "..."}]
}

Na próxima renderização (--skip-extract) o texto editado substitui o da IA, conta como revisado
(confiança 1.0) e nada é pedido à IA de novo.
"""
import json, time
from pathlib import Path

CAMPOS_PAGINA = ("translation", "short", "action", "font")      # mudam o desenho da página
CAMPOS_TEXTO = ("translation", "short", "action", "ocr_fixed")


def caminho(work: Path) -> Path:
    return Path(work) / "revisao.json"


def ler(work: Path) -> dict:
    try:
        d = json.loads(caminho(work).read_text(encoding="utf-8"))
    except Exception:
        d = {}
    for k, v in (("itens", {}), ("qc", []), ("paginas", {}), ("historico", [])):
        d.setdefault(k, v)
    return d


def salvar(work: Path, d: dict):
    Path(work).mkdir(parents=True, exist_ok=True)
    tmp = caminho(work).with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(caminho(work))


def chave(page, id_):
    return f"{page}#{id_}"


def editar(work: Path, page, id_, mudancas: dict, autor="você"):
    """Aplica mudanças num item e registra no histórico (para desfazer/auditar)."""
    d = ler(work); k = chave(page, id_)
    it = d["itens"].setdefault(k, {})
    agora = time.strftime("%Y-%m-%d %H:%M:%S")
    for campo, valor in mudancas.items():
        if campo == "comentario":
            it.setdefault("comentarios", []).append({"autor": autor, "texto": valor, "quando": agora}); continue
        if it.get(campo) != valor:
            d["historico"].append({"quando": agora, "chave": k, "campo": campo, "antes": it.get(campo), "depois": valor, "autor": autor})
            it[campo] = valor
            if campo in CAMPOS_PAGINA and d["paginas"].get(page, {}).get("aprovada"):
                d["paginas"][page]["aprovada"] = False      # quem aprovou viu a página antiga
    d["historico"] = d["historico"][-2000:]
    salvar(work, d)
    return it


def aplicar(res: dict, pages, work: Path, lint=None):
    """Sobrepõe as edições humanas às respostas da IA. res = {(page, id): item da IA}."""
    d = ler(work)
    ocr = {(p["page"], it["id"]): it for p in pages for it in p["items"]}
    n = 0
    for k, ed in d["itens"].items():
        if not any(c in ed for c in CAMPOS_TEXTO):
            continue
        page, _, id_ = k.partition("#")
        key = (page, int(id_))
        if key not in ocr:
            continue
        r = res.get(key) or {"page": page, "id": int(id_), "ocr_fixed": ocr[key]["ocr"], "action": "translate",
                             "translation": "", "short": "", "confidence": 0.0, "needs_image": False, "note": "", "is_sfx": False}
        r = dict(r)
        r.setdefault("translation_ia", r.get("translation", ""))
        for c in CAMPOS_TEXTO:
            if c in ed and ed[c] is not None:
                r[c] = ed[c]
        if "translation" in ed and "short" not in ed:
            r["short"] = ed["translation"]          # a versão curta antiga da IA não vale mais
        r["confidence"] = 1.0; r["humano"] = True
        r["lint"] = lint(r) if lint else []
        res[key] = r; n += 1
    return n


def fontes(fonts: dict, work: Path):
    """Fonte escolhida à mão no modo Letreiramento."""
    for k, ed in ler(work)["itens"].items():
        if ed.get("font"):
            page, _, id_ = k.partition("#")
            key = (page, int(id_))
            if key in fonts:
                fonts[key] = dict(fonts[key], font=ed["font"], font_src="manual")
