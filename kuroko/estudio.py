"""O que o editor pede e precisa dos modelos ou do desenho. Roda no processo próprio dele (operario.py)."""
import json, os, time
from pathlib import Path

from . import batch, desenho, edicao, revisao
from .documento import Documento, abrir_rgb
from .geometria import inside
from .tira import do_capitulo


def _preparar(cap):
    """Idioma e leitura da obra, como na tradução do capítulo."""
    cap = Path(cap); bib = json.loads((cap.parents[1] / "biblia.json").read_text(encoding="utf-8"))
    batch.ambiente(bib, cap / "work"); return cap, bib


def desenhar(cap, pg):
    cap, bib = _preparar(cap)
    return desenho.atualizar(cap, pg, bib)


def ler_caixa(cap, pg, id_):
    """OCR de uma caixa criada à mão; acha também o balão em volta dela, se houver."""
    from .detect import detect
    from .extract import ler_texto
    cap, _ = _preparar(cap); work = cap / "work"; n = revisao.ler(work)["novos"].get(edicao.chave(pg, id_))
    if not n:
        return None
    img = abrir_rgb(next((cap / "input").glob(f"{pg}.*"))); r = ler_texto(img, n["box"])
    d = {"ocr": r["text"].strip(), "ocr_conf": r["conf"], "flags": r["flags"], "segments": r["segments"], **({"em_pe": r["em_pe"]} if r.get("em_pe") else {})}
    if not n.get("bubble"):
        b = next((x["box"] for x in detect(img, threshold=0.2) if x["label"] == "bubble" and x["score"] >= 0.4 and inside(n["box"], x["box"])), None)
        if b:
            d.update(kind="text_bubble", bubble=b)
    edicao.gravar_leitura(work, pg, id_, d)
    return d["ocr"]


def arquivos(cap):
    """Deixa o CBZ e o PDF de prova iguais ao que está no editor, sem IA. Devolve True se refez, False se já estavam em dia,
    None se o capítulo é de uma versão antiga (ver desenho.atualizar)."""
    cap, bib = _preparar(cap); root, out = cap.parents[1], cap / "output"
    for pg in desenho.atrasadas(cap):
        if not desenho.atualizar(cap, pg, bib):
            return None
    pags = sorted(out.glob("*.png")); novo = max(f.stat().st_mtime for f in [*pags, *(cap / "work").glob("paginas.mudou")])
    nome = batch.nome_arquivo(root, cap, bib); feitos = [root / f"{nome}{f}" for f in (".cbz", " - prova.pdf")]
    if all(f.exists() and f.stat().st_mtime >= novo for f in feitos):
        return False
    resumo = desenho._ler(out / "relatorio.json", {}).get("summary", "")
    batch.arquivos(cap, bib, pags, resumo)[2]()
    return True


def psd(cap, pags, destino):
    """Um arquivo em camadas com uma ou mais páginas. Devolve as fontes usadas."""
    from . import psd as formato
    cap, bib = _preparar(cap); doc = Documento.montar(cap / "input", do_capitulo(cap / "work", bib))
    return formato.montar(cap, doc, pags, bib, Path(destino))


def medir():
    """Velocidade da detecção na GPU e na CPU desta máquina."""
    from . import device
    return [{"id": device.CURTO[p], "nome": device.NOME[p], "ms": ms and round(ms)} for p, ms in device.medir()]


def testar_ia(provedor):
    """Manda uma fala curta pelo mesmo caminho da tradução. Devolve o que voltou e quanto demorou."""
    from . import config, limites, llm, provedores as pv
    config.aplicar_env(); so_aqui = dict(MANGA_TRIES="1", MANGA_TIMEOUT="180", MANGA_SRC_LANG="en", MANGA_DST_LANG="pt-br")
    era = {k: os.environ.get(k) for k in so_aqui}; os.environ.update(so_aqui)
    pag = [{"page": "001", "items": [{"id": 1, "kind": "text_bubble", "ocr": "GOOD MORNING! DID YOU SLEEP WELL?", "ocr_conf": 0.99}]}]
    ini, antes, pv.TIMEOUT = time.time(), pv.TIMEOUT, 180; llm.reset_stats()
    try:
        r = llm.pedir_ia([{"type": "text", "text": llm.chapter_payload(pag, {})}], provedor, {"001#1": pag[0]["items"][0]["ocr"]})
        texto = next((i["translation"] for i in r.get("items", []) if i.get("translation")), "")
    except limites.LimiteIA as e:               # as palavras do próprio programa: é o que permite conferir se é isso mesmo
        motivo = " ".join(e.motivo.split())[:300]; dica = limites.login_claude() if provedor == "claude-code" else ""
        raise ValueError(f"{e}." + (f" Resposta original: “{motivo}”." if motivo else "") + (f" {dica[0].upper()}{dica[1:]}." if dica else ""))
    except Exception as e:
        raise ValueError(" ".join(str(e).split())[:400] or type(e).__name__)
    finally:
        pv.TIMEOUT = antes
        for k, v in era.items():                # o próximo pedido deste processo não herda os ajustes do teste
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    if not texto:
        raise ValueError("a IA respondeu, mas não devolveu a tradução")
    return {"texto": texto, "segundos": round(time.time() - ini, 1)}


FUNCOES = {"testar_ia": testar_ia, "desenhar": desenhar, "ler_caixa": ler_caixa, "arquivos": arquivos, "psd": psd, "medir": medir}
