"""Prova para o cliente: as páginas prontas numa tela em que ele comenta no lugar exato e aprova.

A mesma tela sai de dois jeitos: num arquivo .html que funciona sozinho (a resposta volta como texto, colado no Kuroko)
e num link ao vivo (link.py; a resposta chega direto). Nos dois, os comentários viram apontamentos de QC."""
import base64, functools, hashlib, html, io, json, re, secrets, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import paginas, revisao

LARGURA, QUALIDADE = 1000, 60          # dá para ler no computador e cabe numa mensagem (56 páginas: uns 20 MB)
MAX_COMENTARIOS, MAX_TEXTO, MAX_RESPOSTA = 400, 1000, 1 << 20
GUARDA = 20                            # provas lembradas por capítulo
ESTADOS = ("aprovado", "ajustes")
MARCA = re.compile(r"\[kuroko:([A-Za-z0-9_\-\s]+)\]")
TELA = Path(__file__).with_name("web") / "prova.html"


class Invalida(ValueError):
    """A resposta não pode ser lida, com o motivo em texto para a pessoa."""


# ------------------------------------------------------------------ a versão que o cliente vê
@functools.lru_cache(2048)
def _resumo(arq, _quando):
    return hashlib.sha256(Path(arq).read_bytes()).hexdigest()[:12]


def _versao(f: Path):
    return _resumo(str(f), f.stat().st_mtime_ns) if f.exists() else ""


def _imagem(f: Path):
    from .documento import abrir_rgb
    im = abrir_rgb(f)
    if im.width > LARGURA:
        im = im.resize((LARGURA, max(1, round(im.height * LARGURA / im.width))))
    b = io.BytesIO(); tipo = "webp" if im.height < 16000 else "jpeg"       # o WebP não passa de 16383 px
    im.save(b, tipo, quality=QUALIDADE, **({"method": 3} if tipo == "webp" else {}))
    return f"image/{tipo}", b.getvalue(), im.size


def montar(cap: Path, titulo: str, tira=False):
    """Fotografa o capítulo como está agora. Devolve o pacote que vira arquivo ou link."""
    cap = Path(cap); nomes = paginas.nomes(cap); fs = [cap / "output" / f"{p}.png" for p in nomes]
    with ThreadPoolExecutor(4) as ex:
        imgs = list(ex.map(_imagem, fs))
    id_ = secrets.token_hex(6)
    versoes = {p: {"n": p, "v": _versao(f)} for p, f in zip(nomes, fs)}

    def fn(d):
        antigos = [{"page": q["page"], "x": q["x"], "y": q["y"], "texto": q["texto"], "feito": q["estado"] != "aberto"} for q in d["qc"] if q.get("origem") == "cliente"]
        d["provas"] = [*d.get("provas", []), {"id": id_, "quando": time.strftime("%Y-%m-%d %H:%M"), "paginas": versoes}][-GUARDA:]
        return antigos
    return {"id": id_, "titulo": titulo, "tira": bool(tira), "nomes": nomes, "imagens": imgs, "antigos": revisao.alterar(cap / "work", fn)}


def pagina(pacote, fonte, envio=None):
    """O HTML da prova. fonte(k) = endereço da imagem k; envio = para onde mandar a resposta (None: vira texto para copiar)."""
    figs = "".join(f'<figure data-p="{p}"><img src="{fonte(k)}" width="{t[0]}" height="{t[1]}" alt="Página {int(p)}" decoding="async"{" loading=lazy" if envio and k > 1 else ""}></figure>'
                   for k, (p, (_, _, t)) in enumerate(zip(pacote["nomes"], pacote["imagens"])))
    dados = json.dumps({"id": pacote["id"], "titulo": pacote["titulo"], "antigos": pacote["antigos"], "envio": envio}, ensure_ascii=False).replace("<", "\\u003c")
    trocas = {"{{TITULO}}": html.escape(pacote["titulo"]), "{{CLASSE}}": "tira" if pacote["tira"] else "", "{{PAGINAS}}": figs, "{{DADOS}}": dados}
    return re.sub(r"\{\{[A-Z]+\}\}", lambda m: trocas[m[0]], TELA.read_text(encoding="utf-8"))


def arquivo(pacote) -> str:
    return pagina(pacote, lambda k: f"data:{pacote['imagens'][k][0]};base64,{base64.b64encode(pacote['imagens'][k][1]).decode()}")


# ------------------------------------------------------------------ a resposta do cliente
def ler_texto(texto: str) -> dict:
    """Acha a resposta no texto colado (mensagem inteira ou só o código, mesmo com quebras de linha)."""
    m = MARCA.search(texto or "")
    if not m:
        raise Invalida("não achei o código da resposta. Cole a mensagem inteira, até a linha que começa com [kuroko:")
    try:
        cod = re.sub(r"\s", "", m[1]); bruto = base64.urlsafe_b64decode(cod + "=" * (-len(cod) % 4))
        return json.loads(bruto.decode("utf-8"))
    except ValueError:
        raise Invalida("o código da resposta chegou cortado. Peça para o cliente copiar e mandar de novo") from None


def _texto(v, n):
    """Texto de fora: só texto, sem caractere de controle, com tamanho máximo."""
    return "".join(c for c in v if c == "\n" or c.isprintable()).strip()[:n] if isinstance(v, str) else ""


def _num(v):
    return round(min(100.0, max(0.0, float(v))), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 50.0


def receber(cap: Path, resp) -> dict:
    """Guarda a resposta no capítulo. Colar a mesma resposta duas vezes não repete nada."""
    if not isinstance(resp, dict) or resp.get("estado") not in ESTADOS or not isinstance(resp.get("comentarios"), list):
        raise Invalida("a resposta não está no formato esperado")
    nome = _texto(resp.get("nome"), 80)

    def fn(d):
        provas = d.get("provas", []); k = next((k for k, p in enumerate(provas) if p["id"] == resp.get("prova")), None)
        if k is None:
            raise Invalida("esta resposta é de outro capítulo, ou de uma prova antiga demais")
        onde = {v["n"]: pg for pg, v in provas[k]["paginas"].items()}      # página como o cliente viu -> como ela se chama hoje
        novos = perdidos = 0
        for c in resp["comentarios"][:MAX_COMENTARIOS]:
            t = _texto(c.get("texto"), MAX_TEXTO) if isinstance(c, dict) else ""
            if not t:
                continue
            pg, ref = onde.get(str(c.get("pagina"))), f"{provas[k]['id']}:{_texto(c.get('id'), 20)}"
            if not pg:
                perdidos += 1; continue
            q = next((q for q in d["qc"] if q.get("ref") == ref), None)
            if q:
                if q["texto_cliente"] != t:                                # o cliente reescreveu e mandou de novo
                    q.update(texto=t, texto_cliente=t, estado="aberto")
                continue
            d["qc"].append({"id": max([x["id"] for x in d["qc"]] + [0]) + 1, "page": pg, "x": _num(c.get("x")), "y": _num(c.get("y")), "categoria": "texto", "gravidade": "media",
                            "texto": t, "texto_cliente": t, "estado": "aberto", "quando": time.strftime("%Y-%m-%d %H:%M"), "origem": "cliente", "autor": nome, "ref": ref}); novos += 1
        antes = d.get("cliente"); ordem = [p["id"] for p in provas]
        if not antes or antes["prova"] not in ordem[k + 1:]:               # resposta atrasada de uma prova velha não apaga a da nova
            d["cliente"] = {"prova": provas[k]["id"], "estado": resp["estado"], "nome": nome, "recado": _texto(resp.get("recado"), 2000), "quando": time.strftime("%Y-%m-%d %H:%M")}
        return {"novos": novos, "perdidos": perdidos, "estado": resp["estado"], "nome": nome}
    return revisao.alterar(Path(cap) / "work", fn)


def situacao(cap: Path, d=None):
    """O que o cliente respondeu por último, ou None. mudou: páginas diferentes das que ele viu."""
    d = d or revisao.ler(Path(cap) / "work"); c = d.get("cliente"); provas = d.get("provas", [])
    if not c:
        return {"estado": "esperando", "quando": provas[-1]["quando"], "mudou": []} if provas else None
    p = next((p for p in provas if p["id"] == c["prova"]), None); hoje = paginas.nomes(cap)
    visto = p["paginas"] if p else {}
    return {**c, "mudou": [pg for pg in hoje if visto.get(pg, {}).get("v") != _versao(Path(cap) / "output" / f"{pg}.png")]}
