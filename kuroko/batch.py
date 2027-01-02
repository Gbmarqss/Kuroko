"""Lote de capítulos: python -m kuroko.batch URL [URL ...] --provider anthropic --lib biblioteca

Para cada link: baixa, traduz e gera
  biblioteca/<Obra>/<Obra> - Cap. 027 [PT-BR].cbz   (com ComicInfo.xml: obra, capítulo, idioma, resumo)
Os capítulos são processados em ordem numérica e compartilham a bíblia da obra
(fontes, glossário de nomes/termos, resumos), então o capítulo 28 já sabe o que aconteceu no 27."""
import argparse, io, os, json, re, time, zipfile
from .lang import SRC_LANGS, DST_LANGS, NOMES, dst_label, dst_iso, rtl
from pathlib import Path
from xml.sax.saxutils import escape
from functools import partial
from .biblia import arrumar, juntar
from .documento import PAGINA, TIRA, abrir_rgb, chegou_em_png, gravar, guardar_png
from .run import translate_chapter
from .tira import definir, do_capitulo, preparar
from .proof import proof_pdf
from . import consumo, metrics
from .limites import LimiteIA
from .andamento import passo


def safe(s):
    """Nome de pasta/arquivo seguro. "" quando não sobra nome (vazio, "." e ".." sairiam da biblioteca)."""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", s).strip()
    return "" if not s.strip(". ") else s


def chap_label(num: str):
    a, _, b = num.partition(".")
    return f"{int(a):03d}" + (f".{b}" if b else "")


def comicinfo(series, number, pages, summary, url):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ComicInfo xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <Title>{escape(series)} - Capítulo {escape(number)}</Title>
  <Series>{escape(series)}</Series>
  <Number>{escape(number)}</Number>
  <Summary>{escape(summary)}</Summary>
  <PageCount>{pages}</PageCount>
  <LanguageISO>{dst_iso()}</LanguageISO>
  <Manga>{"YesAndRightToLeft" if rtl() else "No"}</Manga>
  <Web>{escape(url)}</Web>
  <Notes>Tradução automática {escape(os.environ.get("MANGA_SRC_LANG", "en").upper())}→{dst_label()} (Kuroko). Revisar itens marcados no relatório.</Notes>
</ComicInfo>"""


def pagina_final(p: Path):
    """(bytes, extensão) de uma página pronta. Página que chegou em JPEG ou WebP sai em JPEG de qualidade alta: em PNG ela
    ocuparia umas 3 vezes mais, sem ganhar nada. A que chegou em PNG sai em PNG, sem perda."""
    veio = next((p.parents[1] / "input").glob(f"{p.stem}.*"), None)
    if veio and chegou_em_png(veio):
        return p.read_bytes(), ".png"
    b = io.BytesIO(); abrir_rgb(p).save(b, "JPEG", quality=95, subsampling=0, optimize=True)
    return b.getvalue(), ".jpg"


def package(series, number, pages, summary, url, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tag = chap_label(number)
    with zipfile.ZipFile(dest, "w") as z:
        z.writestr("ComicInfo.xml", comicinfo(series, number, len(pages), summary, url))
        for i, p in enumerate(pages, 1):
            dados, ext = pagina_final(Path(p)); z.writestr(f"Cap{tag}_p{i:03d}{ext}", dados)
    return dest


def nome_arquivo(root, ch, bible):
    return f"{safe(bible.get('series', root.name))} - Cap. {chap_label(ch.name[3:])} [{dst_label()}]"


def arquivos(ch: Path, bible, paginas, resumo="", url=""):
    """Gera o CBZ do capítulo. Devolve (CBZ, PDF de prova, função que gera o PDF, que é a parte demorada)."""
    root = ch.parents[1]; series = bible.get("series", root.name); num = ch.name[3:]; nome = nome_arquivo(root, ch, bible)
    cbz = package(series, num, paginas, resumo, url, root / f"{nome}.cbz"); pdf = root / f"{nome} - prova.pdf"
    return cbz, pdf, partial(proof_pdf, ch / "input", ch / "work", ch / "output", ch / "output" / "relatorio.json", pdf, f"{series} — Cap. {num}", dst_label())


def ambiente(bible, work, leitura=""):
    """Idiomas e ordem de leitura da obra, onde o resto do programa os procura. Devolve True se o capítulo é uma tira."""
    tira = do_capitulo(work, bible) == TIRA
    os.environ["MANGA_SRC_LANG"] = bible.get("lang", "en"); os.environ["MANGA_DST_LANG"] = bible.get("lang_dst", "pt-br")
    # a obra anterior do lote não muda a desta; webtoon se lê da esquerda para a direita, mesmo em inglês
    os.environ["MANGA_LEITURA"] = bible.get("leitura") or leitura or ("ltr" if tira else "")
    return tira


def main(argv=None, adiar=None):
    """adiar: dicionário onde o redesenho de páginas deixa o PDF de prova para depois (ver operario.py)."""
    from . import config
    config.terminal_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("pastas", nargs="+", help="pastas com as páginas de cada capítulo")
    ap.add_argument("--provider", default=os.environ.get("MANGA_LLM_PROVIDER", "anthropic"),
                    help="anthropic (padrão) | claude-code | codex | antigravity | gemini | openrouter | nvidia, groq... (servicos.py) | local | manual | file")
    ap.add_argument("--lib", default="biblioteca"); ap.add_argument("--skip-extract", action="store_true")
    ap.add_argument("--paginas", default=None, help="só redesenha estas páginas (ex.: 001,004); usado pelo editor")
    ap.add_argument("--ia", default="tudo", choices=["tudo", "caixas", "nada"],
                    help="tudo: pede o que ainda não tem resposta; caixas: só as pedidas no editor; nada: aplica as edições sem chamar a IA")
    ap.add_argument("--series", required=True, help="nome da obra (vai no nome dos arquivos e no CBZ)")
    ap.add_argument("--lang", default=None, choices=SRC_LANGS,
                    help="idioma de origem; fica gravado na bíblia da obra (padrão: o da bíblia, ou en)")
    ap.add_argument("--to", default=None, choices=DST_LANGS,
                    help="idioma de destino; fica na bíblia (padrão: o da bíblia, ou pt-br)")
    ap.add_argument("--leitura", default=None, choices=["rtl", "ltr"],
                    help="ordem de leitura; fica na bíblia (padrão: rtl p/ ja/en, ltr p/ os outros)")
    ap.add_argument("--formato", default=None, choices=[PAGINA, TIRA],
                    help="pagina (mangá, HQ) ou tira (webtoon, manhwa); fica na bíblia (padrão: o da bíblia; em obra nova, pelo tamanho das imagens)")
    a = ap.parse_args(argv); lib = Path(a.lib)
    if not safe(a.series):
        raise SystemExit("--series: dê um nome válido à obra")
    config.aplicar_env()          # chaves guardadas pelo login (cofre do sistema)
    leitura = os.environ.get("MANGA_LEITURA", "")
    infos = []
    for u in a.pastas:
        m = re.search(r"(\d+(?:\.\d+)?)\s*$", Path(u).name)
        if not (Path(u).is_dir() and m):
            raise SystemExit(f"{u}: precisa ser uma pasta cujo nome termina no nº do capítulo (ex.: cap29.1)")
        infos.append({"series": a.series, "chapter": m.group(1), "url": "", "local": Path(u)})
    infos.sort(key=lambda i: float(i["chapter"]))          # ordem da história, não da linha de comando
    todos = []
    for info in infos:
        series, num = info["series"], info["chapter"]
        root = lib / safe(series); ch = root / "capitulos" / f"cap{chap_label(num)}"
        bp = root / "biblia.json"
        bible = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {"series": series}
        antes = json.loads(json.dumps(bible)); arrumar(bible, root)
        bible["lang"] = a.lang or bible.get("lang", "en")
        os.environ["MANGA_SRC_LANG"] = bible["lang"]
        bible["lang_dst"] = a.to or bible.get("lang_dst", "pt-br")
        os.environ["MANGA_DST_LANG"] = bible["lang_dst"]
        if a.leitura or bible.get("leitura"):
            bible["leitura"] = a.leitura or bible["leitura"]
        t = time.time()
        if not (ch / "input").exists():
            (ch / "input").mkdir(parents=True)
            files = sorted(f for f in info["local"].iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
            for k, f in enumerate(files, 1):
                guardar_png(abrir_rgb(f), ch / "input" / f"{k:03d}.png")
        if a.formato:
            bible["formato"] = a.formato
        definir(bible, ch); tira = ambiente(bible, ch / "work", leitura)
        print(f"=== {series} — capítulo {num}" + (" (tira contínua)" if tira else ""))
        if tira:
            passo("ler", 0, 0, "Juntando as imagens da tira"); preparar(ch)
        consumo.ONDE["texto"] = f"{series}, cap. {num}"
        try:
            pages, review, m = translate_chapter(ch / "input", ch / "work", ch / "output", a.provider, bible, a.skip_extract,
                                                 set(a.paginas.split(",")) if a.paginas else None, chap_label(num), a.ia)
        except LimiteIA as e:                   # o que já foi lido e traduzido está em disco: rodar de novo continua daqui
            raise SystemExit(e.linha())
        finally:
            consumo.ONDE["texto"] = ""
        passo("arquivos")
        bible = juntar(bp, antes, bible); gravar(bp, json.dumps(bible, ensure_ascii=False, indent=1))
        cbz, pdf, prova = arquivos(ch, dict(bible, series=series), pages, review["chapter_summary"], info["url"])
        if a.paginas and adiar is not None:
            adiar[pdf] = prova
        else:
            prova()
        print(f"=== pronto em {time.time() - t:.0f}s: {cbz}")
        print(metrics.resumo_texto(m, f"{series} — Cap. {num}"))
        metrics.salvar(m, ch / "output", lib / "metricas.csv", series, num)
        todos.append(m)
    if len(todos) > 1:
        soma = lambda f: sum(f(m) for m in todos)
        print(f"=== Lote: {len(todos)} capítulos · {soma(lambda m: m['paginas'])} páginas · "
              f"{soma(lambda m: m['textos']['total'])} textos · {soma(lambda m: m['ia']['calls'])} pedidos à IA · "
              f"tokens agora {soma(lambda m: m['ia']['in']):,}/{soma(lambda m: m['ia']['out']):,} · "
              f"tokens totais {soma(lambda m: m['ia']['in_total']):,}/{soma(lambda m: m['ia']['out_total']):,} · "
              f"{soma(lambda m: m['sistema']['segundos']):.0f}s")
    print(f"Histórico de métricas: {lib / 'metricas.csv'}")


if __name__ == "__main__":
    main()
