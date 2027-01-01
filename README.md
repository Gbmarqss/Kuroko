<p align="center"><img src="docs/img/marca/banner.png" alt="Kuroko 黒子: tradução de mangá com IA, feita para ser revisada"></p>

<h1><img src="docs/img/marca/icone.png" width="40" align="top" alt=""> Kuroko 黒子</h1>

[![testes](https://github.com/Gbmarqss/Kuroko/actions/workflows/testes.yml/badge.svg)](https://github.com/Gbmarqss/Kuroko/actions/workflows/testes.yml)

**Tradutor automático de mangá EN/JA → PT-BR que limpa os balões e diagrama o texto traduzido na página, sem estragar a arte.**

No teatro japonês, os *kuroko* são os ajudantes vestidos de preto que mexem no palco sem o público notar.
A ideia é essa: uma tradução que parece que sempre esteve ali.

![Original, detecção e tradução lado a lado](docs/img/exemplos/demo.png)

<sub>Página de demonstração desenhada do zero por script (`docs/demo/`).</sub>

### Exemplos reais: japonês → PT-BR

![Diálogo: original em japonês e tradução](docs/img/exemplos/exemplo-ja-dialogo.jpg)

![Cena com SFX: o desenho do SFX fica, a tradução vai pequena ao lado](docs/img/exemplos/exemplo-ja-cena.jpg)

![Texto sobre a arte: o desenho não é apagado, a tradução vai numa legenda discreta](docs/img/exemplos/exemplo-ja-texto-sobre-arte.jpg)

<sub>*Black Jack ni Yoroshiku* (ブラックジャックによろしく) © Shuho Sato (佐藤秀峰). O autor liberou a obra para uso secundário livre, inclusive comercial: [densho810.com/free](https://densho810.com/free/). Tradução feita pelo Kuroko (caps. 1 e 2, revisão por IA).</sub>

---

## O que ele faz

| Etapa | Como | Usa IA? |
|---|---|---|
| Acha balões, falas e textos soltos | detector [`ogkalu/comic-text-and-bubble-detector`](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) (RT-DETR, em ONNX: usa GPU NVIDIA, AMD, Intel ou Mac se houver, senão CPU) | não (modelo local) |
| Acha SFX pequeno, inclinado ou contornado | 2ª passada em blocos ampliados + OCR em 9 ângulos com votação | não |
| Adapta SFX ao padrão BR (não ao pé da letra) | dicionário de ~140 onomatopeias + regra no prompt ([detalhes](docs/sfx.md)) | não |
| Lê o texto | inglês: RapidOCR (PaddleOCR em ONNX) + dicionário para conferir e reler o suspeito; japonês: [manga-ocr](https://github.com/kha-white/manga-ocr) (vertical, furigana); português, espanhol, francês etc.: RapidOCR 3 (PP-OCRv6, com acentos); coreano: PP-OCRv5 | não |
| Corrige o OCR e traduz | LLM só com **texto**, em blocos; recorte da imagem só para trechos duvidosos | **sim** (barato) |
| Confere a tradução | regras: inglês que sobrou ("B-BUT"), caixa alta, tradução vazia | não |
| Escolhe a fonte | compara o traço das letras com 41 fontes livres; no máximo 3 fontes por capítulo, iguais em toda a obra | não |
| Lembra das suas escolhas | estilo da obra (você/tu, honoríficos), suas correções como exemplo e troca de termo em todos os capítulos ([detalhes](docs/interface.md#o-que-o-kuroko-aprende-com-você)) | não |
| Aprovação do cliente | ele comenta em cima da página e aprova, no celular ou no computador, sem instalar nada ([detalhes](docs/prova.md)) | não |
| Continua no Photoshop e no Word | PSD em camadas com texto editável; roteiro em Word ou planilha que volta para o editor ([detalhes](docs/interface.md#continuar-em-outro-programa)) | não |
| Aceita webtoon e manhwa | junta os arquivos numa tira, tira os cortes de cima dos balões e exporta fatias no tamanho da plataforma ([detalhes](docs/webtoon.md)) | não |
| Apaga o original | refaz a cor do balão, inclusive preto, colorido ou em degradê; [LaMa](https://huggingface.co/ogkalu/lama-manga-onnx-dynamic) só onde o fundo é simples | não (modelo local) |
| Preserva a arte | texto solto **sobre o desenho** não é apagado: a tradução vai numa legenda pequena ao lado; SFX desenhado também fica, com nota | não |
| Diagrama | encaixa na área real do balão, empilha texto vertical ("AAH!"), usa a versão curta se não couber | não |
| Entrega | CBZ com `ComicInfo.xml` + PDF de prova (original \| tradução, pendências circuladas) | não |
| Métricas | resumo por capítulo: balões, textos, quanto a IA corrigiu, tokens, tempo, CPU/RAM/GPU ([detalhes](docs/metricas.md)) | não |

A IA entra só onde precisa: corrigir o OCR e traduzir. Todo o resto roda no seu computador.

## Instalação

### Windows

Baixe o `Kuroko-...-instalador.exe` na página de [versões](https://github.com/Gbmarqss/Kuroko/releases) e abra. O que mudou em cada uma está no [CHANGELOG](CHANGELOG.md). Não precisa de Python, terminal nem senha de administrador, e funciona sem placa de vídeo.

O instalador ainda não tem assinatura digital, então o Windows pode avisar "O Windows protegeu o computador": clique em **Mais informações** e **Executar assim mesmo**. Para conferir o arquivo, compare com o `.sha256` da mesma página ([detalhes](docs/instalacao.md#windows-instalador)).

### Pelo código (Windows, Linux e Mac)

Requer **Python 3.11+**. Funciona só com CPU.

```bash
git clone https://github.com/Gbmarqss/kuroko.git
cd kuroko
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt     # núcleo, sem torch
pip install -r requirements-ja.txt  # só se for traduzir de japonês
pip install -e .                    # opcional: cria o comando `kuroko` (kuroko serve, kuroko batch...)
```

Tem placa de vídeo? NVIDIA, AMD, Intel ou Mac: veja qual pacote trocar em [GPU](docs/instalacao.md#gpu). Sem placa, roda em CPU.

Na primeira execução são baixados ~400 MB de modelos do Hugging Face (detector, LaMa e OCR). Depois ficam em cache.

Detalhes, GPU e problemas comuns: [docs/instalacao.md](docs/instalacao.md).

## Interface

```bash
python -m kuroko serve      # abre o editor no navegador: http://localhost:8765
```

Arraste os capítulos (vários `.cbz`, `.zip` ou pastas de imagens de uma vez): o Kuroko acha a obra e o número pelo nome e traduz.
Depois é revisar o que ele marcou, **Aprovar tudo** e exportar. O editor tem
um modo para cada função da equipe (**Tradução**, **Revisão**, **Letreiramento**, **QC**), tema claro e
escuro, e atalhos de teclado. Mova, gire e redimensione o texto direto na página, crie ou junte caixas, limpe sobras com o
pincel e desfaça o que quiser: a página se redesenha em menos de um segundo, sem gastar IA de novo. Detalhes: [docs/interface.md](docs/interface.md).

![Editor do Kuroko no modo Tradução, tema escuro](docs/img/interface/editor-escuro.png)

| | |
|---|---|
| ![Início: a estante com as obras](docs/img/interface/inicio.png) | ![Obra: capítulos, estilo e glossário](docs/img/interface/obra.png) |
| **Início**: a estante e o Importar; quem traduz (assinatura, chave ou LLM local) fica em Ajustes | **Obra**: o próximo passo de cada capítulo, glossário e fila |
| ![Modo Revisão no tema claro](docs/img/interface/revisao.png) | ![Modo QC com original e tradução lado a lado](docs/img/interface/qc-lado-a-lado.png) |
| **Revisão**: original, tradução da IA, comentários e histórico | **QC**: lado a lado, apontamentos na página e aprovação |
| ![Letreiramento com as alças em volta do texto](docs/img/interface/letreiramento.png) | ![Exportar: o que falta conferir e os arquivos](docs/img/interface/exportar.png) |
| **Letreiramento**: mover, girar e redimensionar na própria página | **Exportar**: arquivos sempre em dia com as edições, CBZ, PDF de prova, PNGs, PSD e roteiro |

<sub>Capturas feitas com a página de demonstração (`docs/demo/`) por [`scripts/capturas_interface.js`](scripts/capturas_interface.js).</sub>

**Sem chave de API?** Dá para usar a conta do **ChatGPT** (Codex CLI), a assinatura do **Claude** (Claude Code), a conta **Google** (Antigravity CLI),
**OpenRouter**, a chave grátis do **Gemini** ou a chave de outro serviço (NVIDIA, OpenAI, Groq...): [docs/ia-sem-chave.md](docs/ia-sem-chave.md).

## Uso pela linha de comando

1. Coloque as páginas de cada capítulo numa pasta cujo nome **termina no número do capítulo**:
   ```
   paginas/cap29/001.png, 002.png, ...
   paginas/cap29.1/...
   ```
2. Configure a IA. O padrão é a API do Claude (Sonnet traduz, Opus só nos trechos difíceis):
   ```bash
   ant auth login                     # ou: export ANTHROPIC_API_KEY="sua-chave"
   ```
   Prefere rodar no seu PC, sem custo por token? Use `--provider local` com Ollama/llama.cpp ([LLM local](docs/llm-local.md)).
   Sem chave: `--provider codex` (conta do ChatGPT), `antigravity` (conta Google), `manual` + Claude Code via MCP, `gemini` ou `openrouter` ([IA sem chave](docs/ia-sem-chave.md)).
3. Rode:
   ```bash
   python -m kuroko.batch paginas/cap29 paginas/cap29.1 --series "Nome da Obra"            # inglês
   python -m kuroko.batch raw/cap01 --series "Nome da Obra" --lang ja                      # japonês
   python -m kuroko.batch hq/cap01 --series "Minha HQ" --lang pt --to en --leitura ltr     # PT-BR → inglês
   python -m kuroko.batch ep/cap01 --series "Minha Manhwa" --lang ko --formato tira        # webtoon em coreano
   ```

Saída em `biblioteca/Nome da Obra/`:

```
Nome da Obra - Cap. 029 [PT-BR].cbz          ← abre no Mihon/Tachiyomi, Komga, Kavita, CDisplayEx...
Nome da Obra - Cap. 029 [PT-BR] - prova.pdf  ← original | tradução, com o que revisar circulado
biblia.json                                  ← nomes, gênero, glossário e fontes da obra
../metricas.csv                              ← histórico: uma linha por capítulo (tokens, tempo, GPU...)
capitulos/cap029/{input,work,output}/        ← páginas, leituras do OCR e páginas traduzidas
```

Os capítulos são processados em ordem e compartilham a `biblia.json`. Assim, o capítulo 30 já sabe o gênero de cada personagem e como um termo foi traduzido no 29.

Mais opções, variáveis de ambiente e como revisar: [docs/uso.md](docs/uso.md).

## Documentação

- [Instalação](docs/instalacao.md)
- [Interface: editor, modos e atalhos](docs/interface.md)
- [IA sem chave: ChatGPT, Claude Code, OpenRouter, Gemini](docs/ia-sem-chave.md)
- [Uso e configuração](docs/uso.md)
- [Revisão humana (ou por IA) dos pendentes](docs/revisao.md)
- [Prova para o cliente](docs/prova.md)
- [SFX: por que não traduzir ao pé da letra](docs/sfx.md)
- [Métricas: tokens, GPU e quanto a IA corrigiu](docs/metricas.md)
- [Como funciona por dentro](docs/arquitetura.md)
- [Modelos de IA: custo e qualidade](docs/modelos.md)
- [Japonês → PT-BR](docs/japones.md)
- [Webtoon e manhwa](docs/webtoon.md)
- [LLM local no seu computador (Ollama, llama.cpp)](docs/llm-local.md)
- [Fontes incluídas e licenças](kuroko/fonts/FONTES.md)

## Desenvolvimento

```
kuroko/            código (pipeline, interface web em kuroko/web/, servidor MCP, provedores de IA)
kuroko/fonts/      fontes livres usadas na diagramação
tests/             testes (pytest); tests/stubs/ imita os programas oficiais, sem chamar IA nenhuma
scripts/           benchmark de modelos, capturas da interface e chaves de licença
docs/              documentação, imagens (docs/img/{exemplos,interface,marca}) e a página de demonstração
```

```bash
pip install pytest && python -m pytest -q
```

Os testes rodam no GitHub Actions (Linux e Windows) a cada push.

## Limitações conhecidas

- O caminho mais testado é **inglês → PT-BR**. **Japonês** (`--lang ja`, [detalhes](docs/japones.md)) ainda é recente: SFX desenhado sai como legenda ao lado, não redesenhado.
- Outros pares (ex.: **PT-BR → inglês** para quem publica HQ brasileira lá fora; também ES, FR, IT, DE) funcionam, mas só foram testados em página de demonstração ([como usar](docs/uso.md#traduzir-para-outros-idiomas-ex-pt-br--en)).
- **Coreano** só foi medido em balões gerados por computador, ainda não em manhwa de verdade ([detalhes](docs/webtoon.md#coreano)).
- SFX desenhado à mão, com retícula dentro das letras, às vezes não é lido. Ele sai em laranja no PDF de prova ("SFX? não lido").
- O OCR de japonês (manga-ocr) às vezes "lê" texto em desenhos (prédios, retícula). A IA marca isso como `keep`, mas vale conferir no PDF de prova.
- Os modelos grátis do OpenRouter foram testados e não deram conta (lentos, caem com 429/503, erram nomes). O provedor continua disponível (`--provider openrouter`), mas não é recomendado.

## Uso responsável

O Kuroko é uma ferramenta. Use-o só com obras que você tem direito de traduzir: licenciadas, próprias ou com autorização do detentor dos direitos. Não suba páginas de terceiros para este repositório.

## Licença

O código do Kuroko é licenciado sob a [GNU AGPL v3](LICENSE) (`AGPL-3.0-only`). Copyright © 2026 Gbmarqss.

Em resumo: você pode usar, modificar e distribuir, inclusive comercialmente. Se distribuir uma versão modificada, ou
oferecê-la pela internet, precisa disponibilizar o código dela sob a mesma licença. O que vale é o texto da licença.

Quem não pode seguir a AGPL pode pedir ao autor uma licença comercial. Para mandar código, leia [CONTRIBUTING.md](CONTRIBUTING.md).

A AGPL não muda a licença do que é de terceiros:

- os ícones e a letra da interface seguem as [licenças deles](kuroko/web/LICENCAS.md);
- as fontes em `kuroko/fonts/` seguem as [próprias licenças](kuroko/fonts/FONTES.md);
- os trechos de *Black Jack ni Yoroshiku* em `docs/img/exemplos/` são © Shuho Sato, nos [termos do autor](https://densho810.com/free/);
- as listas de palavras do [wordfreq](https://github.com/rspeer/wordfreq), de Robyn Speer, seguem a CC BY-SA 4.0;
- os modelos de IA baixados na primeira execução seguem as licenças de quem os publicou.
