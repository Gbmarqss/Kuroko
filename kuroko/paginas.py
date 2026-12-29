"""Páginas de um capítulo já aberto no editor: mudar de lugar, apagar, acrescentar e trocar a imagem.

O número da página é o nome do arquivo e a chave de tudo o que se sabe dela (textos lidos, respostas da IA, edições,
camada limpa, apontamentos). Aqui tudo muda junto, então nada precisa ser lido nem traduzido de novo.
"""
import json, os, shutil
from pathlib import Path

from .documento import Documento, EXT, gravar


def nomes(cap: Path):
    return sorted(p.stem for p in (cap / "input").iterdir() if p.suffix.lower() in EXT)


def _json(arq):
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def marcar(cap: Path):
    """CBZ, PDF e fatias já gerados ficam desatualizados."""
    (cap / "work").mkdir(exist_ok=True); (cap / "work" / "paginas.mudou").write_text("", encoding="utf-8")


def _arquivos(cap, pg):
    limpa = cap / "work" / "limpa"
    fs = [*(cap / "input").glob(f"{pg}.*"), cap / "output" / f"{pg}.png", cap / "work" / f"{pg}.json",
          *(limpa / f"{pg}{s}" for s in (".png", ".json", ".pincel.png", ".pincel.json"))]
    return [f for f in fs if f.exists()]


def _mover(pares):
    """Renomeia tudo ou nada: se um arquivo estiver em uso (Windows), os anteriores voltam."""
    feitos = []
    try:
        for de, para in pares:
            os.replace(de, para); feitos.append((de, para))
    except OSError:
        for de, para in reversed(feitos):
            os.replace(para, de)
        raise ValueError("um arquivo da página está em uso por outro programa; feche-o e tente de novo")


def _dados(cap: Path, novo):
    """Troca o número da página em tudo que está gravado. novo(pg) devolve o número novo, ou None se ela sai."""
    work = cap / "work"

    def lista(itens):
        return [dict(r, page=novo(str(r["page"]))) for r in itens if novo(str(r.get("page")))]

    def chaves(d):
        out = {}
        for k, v in d.items():
            pg, sep, i = k.partition("#")
            if novo(pg):
                out[novo(pg) + sep + i] = v
        return out
    for nome in ("traducao.json", "respostas.json"):
        d = _json(work / nome)
        if d is not None:
            gravar(work / nome, json.dumps(sorted(lista(d), key=lambda r: (r["page"], r["id"])), ensure_ascii=False, indent=1))
    rel = _json(cap / "output" / "relatorio.json")
    if rel:
        rel["items"] = sorted(lista(rel.get("items", [])), key=lambda r: (r["page"], r.get("id", 9999)))
        gravar(cap / "output" / "relatorio.json", json.dumps(rel, ensure_ascii=False, indent=1))
    # respostas da IA: os arquivos têm as páginas no nome, então viram um só
    fs = sorted(work.glob("llm_bloco_*.json")) + sorted(work.glob("llm_extra_*.json")); its = {}
    for f in fs:
        for r in (_json(f) or {}).get("items", []):
            its[str(r.get("page")), r.get("id")] = r
    if fs:
        gravar(work / "llm_bloco_editado.json", json.dumps({"items": lista(its.values()), "glossary": [], "chapter_summary": ""}, ensure_ascii=False, indent=1))
    for f in [f for f in fs if f.name != "llm_bloco_editado.json"] + list(work.glob("pendente_*.json")):
        f.unlink()
    esc = _json(work / "llm_escalate.json")
    if esc:
        esc["items"] = lista(esc.get("items", [])); esc["ids"] = sorted(chaves(dict.fromkeys(esc.get("ids", []))))
        gravar(work / "llm_escalate.json", json.dumps(esc, ensure_ascii=False, indent=1))
    av = _json(work / "llm_caixas.json")
    if av:
        av = {k: dict(v, resposta=dict(v["resposta"], page=k.split("#")[0])) for k, v in chaves(av).items()}
        gravar(work / "llm_caixas.json", json.dumps(av, ensure_ascii=False, indent=1))
    rev = _json(work / "revisao.json")
    if rev:
        for c in ("itens", "novos", "pincel", "paginas"):
            rev[c] = chaves(rev.get(c, {}))
        rev["qc"] = lista(rev.get("qc", []))
        for p in rev.get("provas", []):                 # o comentário do cliente acha a página que ele viu, mesmo renumerada
            p["paginas"] = chaves(p["paginas"])
        rev["historico"] = [dict(h, chave=next(iter(chaves({h["chave"]: 0})))) for h in rev.get("historico", []) if novo(h["chave"].split("#")[0])]
        gravar(work / "revisao.json", json.dumps(rev, ensure_ascii=False, indent=1))
    des = _json(work / "desfazer.json")
    if des:
        fica = [bool(novo(p["pagina"])) for p in des["passos"]]; des["pos"] = sum(fica[:des["pos"]])
        des["passos"] = [dict(p, pagina=novo(p["pagina"]), mud=[[[m[0][0], next(iter(chaves({m[0][1]: 0}))), *m[0][2:]], m[1], m[2]] for m in p["mud"]])
                         for p, f in zip(des["passos"], fica) if f]
        gravar(work / "desfazer.json", json.dumps(des, ensure_ascii=False))
    for f in work.glob("[0-9]*.json"):
        d = _json(f)
        if d and d.get("page") != f.stem:
            gravar(f, json.dumps(dict(d, page=f.stem), ensure_ascii=False, indent=1))


def _refazer_documento(cap):
    d = _json(cap / "work" / "documento.json")
    if d:
        Documento.montar(cap / "input", d["tipo"]).salvar(cap / "work" / "documento.json")
    marcar(cap)


def arranjar(cap: Path, ordem, entram=()):
    """ordem = páginas atuais na ordem nova (as que faltarem são apagadas), com None no lugar de cada imagem de `entram`."""
    antes = nomes(cap); ficam = [p for p in ordem if p]
    if len(set(ficam)) != len(ficam) or set(ficam) - set(antes):
        raise ValueError("lista de páginas inválida")
    if not ordem:
        raise ValueError("o capítulo precisa ter pelo menos uma página")
    if len(ordem) > 999:
        raise ValueError("no máximo 999 páginas por capítulo")
    mapa = {p: f"{k:03d}" for k, p in enumerate(ordem, 1) if p}; lixo = cap / "apagadas~"
    shutil.rmtree(lixo, ignore_errors=True); lixo.mkdir()
    pares, volta = [], []
    for p in antes:
        if mapa.get(p) == p:
            continue
        for f in _arquivos(cap, p):
            if p not in mapa:
                pares.append((f, lixo / f"{f.parent.name}-{f.name}")); continue
            meio = f.with_name("~" + f.name); pares.append((f, meio)); volta.append((meio, f.with_name(mapa[p] + f.name[len(p):])))
    livres = iter(entram)
    for k, p in enumerate(ordem, 1):
        if not p:
            tmp = cap / "input" / f"~nova{k:03d}.tmp"; next(livres).save(tmp, "PNG", compress_level=3)
            volta.append((tmp, cap / "input" / f"{k:03d}.png"))
    try:
        _mover(pares + volta)
    except ValueError:
        for t in (cap / "input").glob("~nova*.tmp"):
            t.unlink()
        raise
    if pares:
        _dados(cap, mapa.get)
    shutil.rmtree(lixo, ignore_errors=True); _refazer_documento(cap)
    return mapa


def _escalar(cap, pg, k):
    """Mesma página em outra resolução: caixas, posições e pinceladas acompanham."""
    r = lambda v: int(round(v * k)); caixa = lambda b: [r(v) for v in b] if b else b
    work = cap / "work"

    def item(it):
        return {**it, **{c: caixa(it[c]) for c in ("box", "bubble") if c in it},
                "segments": [dict(s, box=caixa(s["box"])) for s in it.get("segments") or []]}
    d = _json(work / f"{pg}.json")
    if d:
        d["items"] = [item(i) for i in d["items"]]; d["size"] = [r(v) for v in d["size"]]
        d["sfx_suspeitos"] = [dict(s, box=caixa(s["box"])) for s in d.get("sfx_suspeitos", [])]
        gravar(work / f"{pg}.json", json.dumps(d, ensure_ascii=False, indent=1))
    rev = _json(work / "revisao.json")
    if rev:
        for ch, it in rev["itens"].items():
            if ch.split("#")[0] == pg:
                it.update({c: caixa(it[c]) for c in ("quadro", "desl") if it.get(c)})
                if it.get("tamanho"):
                    it["tamanho"] = max(4, r(it["tamanho"]))
        rev["novos"] = {ch: item(n) if ch.split("#")[0] == pg else n for ch, n in rev.get("novos", {}).items()}
        for t in rev.get("pincel", {}).get(pg, {}).values():
            t["r"] = max(1, r(t["r"])); t["pts"] = [caixa(p) for p in t["pts"]]
        gravar(work / "revisao.json", json.dumps(rev, ensure_ascii=False, indent=1))
    des = _json(work / "desfazer.json")
    if des:                                 # os passos desta página guardam as medidas antigas
        fica = [p["pagina"] != pg for p in des["passos"]]; des["pos"] = sum(fica[:des["pos"]])
        des["passos"] = [p for p, f in zip(des["passos"], fica) if f]; gravar(work / "desfazer.json", json.dumps(des, ensure_ascii=False))


def trocar(cap: Path, pg: str, img, manter: bool):
    """Troca a imagem de uma página. manter: é a mesma página (outra versão ou resolução) e os textos continuam valendo."""
    from PIL import Image
    velha = next((cap / "input").glob(f"{pg}.*"), None)
    if velha is None:
        raise ValueError("página não encontrada")
    with Image.open(velha) as im:
        W, H = im.size
    if manter and abs((img.width / W) / (img.height / H) - 1) > 0.01:
        raise ValueError("a imagem nova tem outra proporção: não dá para manter os textos no lugar")
    tmp = cap / "input" / f"~{pg}.tmp"; img.save(tmp, "PNG", compress_level=3)
    nova = cap / "input" / f"{pg}.png"
    try:
        os.replace(tmp, nova)               # a antiga só sai com a nova já no lugar
        if velha.suffix.lower() != ".png":
            try:
                velha.unlink()
            except OSError:
                nova.unlink(missing_ok=True); raise
    except OSError:
        tmp.unlink(missing_ok=True); raise ValueError("a imagem da página está em uso por outro programa; feche-o e tente de novo")
    for f in _arquivos(cap, pg):
        if f.parent.name != "input" and not (manter and f.parent == cap / "work"):
            f.unlink()
    if not manter:
        _dados(cap, lambda p: None if p == pg else p)
    elif img.width != W:
        _escalar(cap, pg, img.width / W)
    _refazer_documento(cap)
