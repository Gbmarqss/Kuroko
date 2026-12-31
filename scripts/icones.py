"""Gera kuroko/web/icones.js com só os ícones usados na interface.

    npm pack @fluentui/svg-icons && tar xzf fluentui-svg-icons-*.tgz
    python scripts/icones.py package/icons

Fluent UI System Icons, da Microsoft (MIT). Cada ícone leva o traço e a versão cheia, que aparece no que está ligado.
"""
import re, sys
from pathlib import Path

USADOS = dict(p.split("=") for p in """ajustes=settings sel=cursor nova=text_add pincel=paint_brush desfazer=arrow_undo refazer=arrow_redo caixas=square_hint juntar=table_cells_merge
dividir=split_horizontal apagar=delete mais=add menos=subtract pontos=more_horizontal sol=weather_sunny lua=weather_moon ajuda=question_circle exportar=arrow_export baixar=arrow_download trazer=arrow_import
pasta=folder_open traduzir=translate revisar=clipboard_checkmark letras=text_font qc=comment fechar=dismiss certo=checkmark_circle visto=checkmark erro=error_circle alerta=warning abaixo=chevron_down direita=chevron_right
livro=book_letter lapis=edit formato=document imagens=image_multiple imagem=image_add celular=phone link=link ia=sparkle maquina=desktop atualizar=arrow_sync contagotas=eyedropper busca=search copiar=copy
cliente=person_feedback estante=library esquerda=arrow_left paradireita=arrow_right psd=layer roteiro=document_text enviar=send largura=arrow_autofit_width inteira=page_fit refazerauto=arrow_reset chave=key""".split())


def caminho(pasta, nome, estilo):
    f = next((f for t in (20, 16, 24) if (f := pasta / f"{nome}_{t}_{estilo}.svg").exists()), None)
    if not f:
        sys.exit(f"não achei {nome} ({estilo})")
    s = f.read_text(encoding="utf-8"); lado = re.search(r'viewBox="0 0 (\d+) ', s)[1]
    return lado, "".join(re.findall(r'<path[^>]*? d="([^"]+)"', s))


def main():
    pasta = Path(sys.argv[1]); linhas = []
    for eu, nome in USADOS.items():
        (l1, a), (l2, b) = caminho(pasta, nome, "regular"), caminho(pasta, nome, "filled")
        assert l1 == l2 and a and b, nome
        linhas.append(f'  {eu}: ico({l1}, "{a}", "{b}"),')
    (Path(__file__).resolve().parents[1] / "kuroko" / "web" / "icones.js").write_text(
        "// Gerado por scripts/icones.py. Fluent UI System Icons, (c) Microsoft Corporation, licença MIT (LICENCAS.md)\n"
        'const ico = (l, traco, cheio) => `<svg class="ic" viewBox="0 0 ${l} ${l}" aria-hidden="true"><path d="${traco}"/><path class="cheio" d="${cheio}"/></svg>`;\n'
        "export const ICO = {\n" + "\n".join(linhas) + "\n};\n", encoding="utf-8")
    print(f"{len(linhas)} ícones")


if __name__ == "__main__":
    main()
