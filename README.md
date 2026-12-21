<p align="center"><img src="docs/img/icone.png" width="160" alt="Ícone do Kuroko"></p>

# Kuroko 黒子

**Tradutor automático de mangá EN/JA → PT-BR que limpa os balões e diagrama o texto traduzido na página, sem estragar a arte.**

No teatro japonês, os *kuroko* são os ajudantes vestidos de preto que mexem no palco sem o público notar.
A ideia é essa: uma tradução que parece que sempre esteve ali.

![Original, detecção e tradução lado a lado](docs/img/demo.png)

<sub>Página de demonstração desenhada do zero por script (`docs/demo/`).</sub>

### Exemplos reais: japonês → PT-BR

![Diálogo: original em japonês e tradução](docs/img/exemplo-ja-dialogo.jpg)

![Cena com SFX: o desenho do SFX fica, a tradução vai pequena ao lado](docs/img/exemplo-ja-cena.jpg)

![Texto sobre a arte: o desenho não é apagado, a tradução vai numa legenda discreta](docs/img/exemplo-ja-texto-sobre-arte.jpg)

<sub>*Black Jack ni Yoroshiku* (ブラックジャックによろしく) © Shuho Sato (佐藤秀峰). O autor liberou a obra para uso secundário livre, inclusive comercial: [densho810.com/free](https://densho810.com/free/). Tradução feita pelo Kuroko (caps. 1 e 2, revisão por IA).</sub>

---

## O que ele faz

| Etapa | Como | Usa IA? |
|---|---|---|
| Acha balões, falas e textos soltos | detector [`ogkalu/comic-text-and-bubble-detector`](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) (RT-DETR, em ONNX: usa GPU NVIDIA, AMD, Intel ou Mac se houver, senão CPU) | não (modelo local) |
| Acha SFX pequeno, inclinado ou contornado | 2ª passada em blocos ampliados + OCR em 9 ângulos com votação | não |
| Adapta SFX ao padrão BR (não ao pé da letra) | dicionário de ~140 onomatopeias + regra no prompt ([detalhes](docs/sfx.md)) | não |
| Lê o texto | inglês: RapidOCR (PaddleOCR em ONNX) + dicionário para conferir e reler o suspeito; japonês: [manga-ocr](https://github.com/kha-white/manga-ocr) (vertical, furigana); português, espanhol, francês etc.: RapidOCR 3 (PP-OCRv6, com acentos) | não |
| Corrige o OCR e traduz | LLM só com **texto**, em blocos; recorte da imagem só para trechos duvidosos | **sim** (barato) |
| Confere a tradução | regras: inglês que sobrou ("B-BUT"), caixa alta, tradução vazia | não |
| Escolhe a fonte | compara o traço das letras com 41 fontes livres; no máximo 3 fontes por capítulo, iguais em toda a obra | não |
| Apaga o original | cor lisa no balão; [LaMa](https://huggingface.co/ogkalu/lama-manga-onnx-dynamic) só onde o fundo é simples | não (modelo local) |
| Preserva a arte | texto solto **sobre o desenho** não é apagado: a tradução vai numa legenda pequena ao lado; SFX desenhado também fica, com nota | não |
| Diagrama | encaixa na área real do balão, empilha texto vertical ("AAH!"), usa a versão curta se não couber | não |
| Entrega | CBZ com `ComicInfo.xml` + PDF de prova (original \| tradução, pendências circuladas) | não |
| Métricas | resumo por capítulo: balões, textos, quanto a IA corrigiu, tokens, tempo, CPU/RAM/GPU ([detalhes](docs/metricas.md)) | não |

A IA entra só onde precisa: corrigir o OCR e traduzir. Todo o resto roda no seu computador.

## Instalação rápida

Requer **Python 3.10+**. Funciona só com CPU.

```bash
git clone https://github.com/Gbmarqss/kuroko.git
cd kuroko
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt     # núcleo, sem torch
pip install -r requirements-ja.txt  # só se for traduzir de japonês
```

Tem placa de vídeo? NVIDIA, AMD, Intel ou Mac: veja qual pacote trocar em [GPU](docs/instalacao.md#gpu). Sem placa, roda em CPU.

Na primeira execução são baixados ~400 MB de modelos do Hugging Face (detector, LaMa e OCR). Depois ficam em cache.

Detalhes, GPU e problemas comuns: [docs/instalacao.md](docs/instalacao.md).

## Interface

```bash
python -m kuroko serve      # abre o editor no navegador: http://localhost:8765
```

Crie a obra, arraste as páginas (imagens, `.cbz` ou `.zip`), escolha a IA e acompanhe a fila. O editor tem
um modo para cada função da equipe (**Tradução**, **Revisão**, **Letreiramento**, **QC**), tema claro e
escuro, e atalhos de teclado. Edite um texto, clique em **Redesenhar** e a página é refeita na hora, sem
gastar IA de novo. Detalhes: [docs/interface.md](docs/interface.md).

![Editor do Kuroko](docs/img/editor.png)

**Sem chave de API?** Dá para usar a conta do **ChatGPT** (Codex CLI), a assinatura do **Claude** (Claude Code),
login do **OpenRouter** pelo navegador ou a chave grátis do **Gemini**: [docs/ia-sem-chave.md](docs/ia-sem-chave.md).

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
   Sem chave: `--provider codex` (conta do ChatGPT), `manual` + Claude Code via MCP, `gemini` ou `openrouter` ([IA sem chave](docs/ia-sem-chave.md)).
3. Rode:
   ```bash
   python -m kuroko.batch paginas/cap29 paginas/cap29.1 --series "Nome da Obra"            # inglês
   python -m kuroko.batch raw/cap01 --series "Nome da Obra" --lang ja                      # japonês
   python -m kuroko.batch hq/cap01 --series "Minha HQ" --lang pt --to en --leitura ltr     # PT-BR → inglês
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
- [SFX: por que não traduzir ao pé da letra](docs/sfx.md)
- [Métricas: tokens, GPU e quanto a IA corrigiu](docs/metricas.md)
- [Como funciona por dentro](docs/arquitetura.md)
- [Modelos de IA: custo e qualidade](docs/modelos.md)
- [Japonês → PT-BR](docs/japones.md)
- [LLM local no seu computador (Ollama, llama.cpp)](docs/llm-local.md)
- [Fontes incluídas e licenças](fonts/FONTES.md)

## Limitações conhecidas

- O caminho mais testado é **inglês → PT-BR**. **Japonês** (`--lang ja`, [detalhes](docs/japones.md)) ainda é recente: SFX desenhado sai como legenda ao lado, não redesenhado.
- Outros pares (ex.: **PT-BR → inglês** para quem publica HQ brasileira lá fora; também ES, FR, IT, DE) funcionam, mas só foram testados em página de demonstração ([como usar](docs/uso.md#traduzir-para-outros-idiomas-ex-pt-br--en)).
- SFX desenhado à mão, com retícula dentro das letras, às vezes não é lido. Ele sai em laranja no PDF de prova ("SFX? não lido").
- O OCR de japonês (manga-ocr) às vezes "lê" texto em desenhos (prédios, retícula). A IA marca isso como `keep`, mas vale conferir no PDF de prova.
- Os modelos grátis do OpenRouter foram testados e não deram conta (lentos, caem com 429/503, erram nomes). O provedor continua disponível (`--provider openrouter`), mas não é recomendado.

## Uso responsável

O Kuroko é uma ferramenta. Use-o só com obras que você tem direito de traduzir: licenciadas, próprias ou com autorização do detentor dos direitos. Não suba páginas de terceiros para este repositório.
