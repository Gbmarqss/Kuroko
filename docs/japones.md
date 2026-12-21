# Japonês → PT-BR

```bash
python -m kuroko.batch paginas/cap001 paginas/cap002 --series "Nome da Obra" --lang ja
```

O `--lang ja` fica gravado na bíblia da obra (`biblia.json`). Depois disso, os próximos capítulos da mesma obra já saem em japonês sem precisar repetir a opção.

## O que muda em relação ao inglês

| Etapa | Inglês | Japonês |
|---|---|---|
| Detecção | mesmo detector | mesmo detector (ele foi treinado também em mangá japonês) |
| OCR | RapidOCR + dicionário + releitura | [manga-ocr](https://github.com/kha-white/manga-ocr): lê o bloco inteiro, inclusive texto vertical e furigana |
| 2ª passada de SFX | sim (procura letras latinas) | não |
| Prompt | inglês → PT-BR | japonês → PT-BR no padrão das editoras BR: honoríficos (-san, -kun, -sensei), registro de fala, termos técnicos, datas |
| Caixa do texto | segue o original | MAIÚSCULAS, como nas edições BR (`MANGA_CAIXA=normal` desliga) |
| Diagramação | pode empilhar letra por letra ("AAH!") | na horizontal, dentro do balão alto e estreito, com fonte calculada pelo tamanho dos ideogramas |
| SFX desenhado | apagado e redesenhado em PT-BR | **legenda**: a arte fica e a tradução vai pequena ao lado (`MANGA_SFX_JA`) |
| Checagem | inglês que sobrou | caractere japonês que sobrou, tradução vazia |

## SFX em japonês (`MANGA_SFX_JA`)

Onomatopeia japonesa costuma ser parte do desenho: grande, com traço de pincel e sobreposta à arte. Apagar e redesenhar estraga o quadro, e as editoras BR quase sempre fazem diferente: mantêm o desenho e põem a tradução pequena ao lado.

| Valor | Efeito |
|---|---|
| `legenda` (padrão) | mantém a arte e escreve a tradução pequena ao lado (embaixo, em cima ou dos lados, onde couber) |
| `substituir` | apaga e redesenha como texto solto (igual ao fluxo em inglês) |
| `manter` | não traduz SFX |

A IA marca o que é SFX no campo `is_sfx` da resposta. Só texto fora de balão vira legenda: uma onomatopeia dentro de balão é fala e é traduzida normalmente. A exceção é SFX desenhado em forma de balão e escrito só em katakana (ex.: o プルルル do telefone): esse também fica intacto, com legenda.

## Texto sobre a arte (`MANGA_TEXTO_ARTE`)

Narração ou fala solta escrita **por cima do desenho** (cidade à noite, close de personagem) não é apagada no modo padrão `discreto`: a arte fica como está e a tradução vai numa caixinha branca pequena, ao lado do texto original, sem cobrir balões nem outras traduções. Texto solto sobre fundo liso (branco) continua sendo substituído normalmente. Vale para inglês também.

Para o comportamento antigo (apagar com LaMa e redesenhar no lugar): `MANGA_TEXTO_ARTE=substituir`.

## Instalação

O `manga-ocr` está no `requirements-ja.txt` (`pip install -r requirements-ja.txt`), porque usa PyTorch. Na primeira execução ele baixa o modelo (~450 MB) do Hugging Face.

## Obra de teste com licença livre

*Black Jack ni Yoroshiku* (ブラックジャックによろしく), de Shuho Sato, tem **uso secundário livre, inclusive comercial**, desde 2012. O autor distribui os PDFs em japonês e em inglês em <https://densho810.com/free/>. É uma boa obra para testar, e a versão em inglês serve de referência para comparar a tradução.

Dentro do PDF as páginas já são JPEG. Para extrair:

```bash
pdfimages -j 001bj.pdf paginas/p
```

Separe os capítulos em pastas (`cap001`, `cap002`, ...) olhando as páginas de título ("第1話", "第2話").

Mesmo com licença livre, **não suba páginas para este repositório**: o repositório é só do código.
