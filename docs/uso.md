# Uso e configuração

## Lote de capítulos (o jeito normal)

```bash
python -m kuroko.batch PASTA [PASTA ...] --series "Nome da Obra" [opções]
```

| Opção | Padrão | Para quê |
|---|---|---|
| `--series` | obrigatório | nome da obra: vai no nome dos arquivos, no CBZ e na pasta da biblioteca |
| `--provider` | `anthropic` | `anthropic` (Claude), `codex` (conta do ChatGPT), `antigravity` (conta Google), `claude-code` (assinatura Claude, experimental), `manual` (pendentes para o Claude Code via MCP), `gemini`, `openrouter`, `local` (Ollama/llama.cpp no seu PC, [detalhes](llm-local.md)) ou `file` (só lê respostas já gravadas). Sem chave: [IA sem chave](ia-sem-chave.md) |
| `--paginas` | — | só redesenha estas páginas (ex.: `001,004`), usando OCR e IA já guardados; páginas ainda sem resultado entram junto |
| `--lib` | `biblioteca` | onde ficam as obras traduzidas |
| `--skip-extract` | desligado | reaproveita a detecção e o OCR da execução anterior (bem mais rápido) |
| `--lang` | o da bíblia, ou `en` | idioma de origem: `en`, `ja` ([japonês](japones.md)), `ko` ([coreano](webtoon.md#coreano)), `pt`, `es`, `fr`, `it` ou `de`. Fica gravado na bíblia da obra |
| `--to` | o da bíblia, ou `pt-br` | idioma de destino: `pt-br`, `en`, `es`, `fr`, `it` ou `de`. Fica gravado na bíblia |
| `--formato` | o da bíblia; em obra nova, pelo tamanho das imagens | `pagina` (mangá, HQ) ou `tira` ([webtoon e manhwa](webtoon.md)). Fica gravado na bíblia |
| `--leitura` | `rtl` para `ja`/`en` em páginas, `ltr` para os demais e para `tira` | ordem de leitura dos balões: `rtl` (mangá, direita→esquerda) ou `ltr` (quadrinho ocidental/BR). Fica gravado na bíblia |

**Pastas de entrada:** cada pasta é um capítulo, e o nome dela termina no número do capítulo (`cap29`, `capitulo 29.1`, `30`).
São aceitas imagens `.png`, `.jpg`, `.jpeg` e `.webp`, em ordem alfabética, então numere as páginas com zeros à esquerda (`001.png`).
Os capítulos são traduzidos em ordem numérica, não na ordem em que foram passados na linha de comando.

## Traduzir para outros idiomas (ex.: PT-BR → EN)

Pensado para quem publica quadrinho brasileiro e quer levar a obra para fora:

```bash
python -m kuroko.batch paginas/cap01 --series "Minha HQ" --lang pt --to en --leitura ltr
```

- O OCR de idiomas latinos que não são inglês usa o RapidOCR 3 (PP-OCRv6), que lê acentos (`VOCÊ`, `JÁ`, `ESTAÇÃO`).
- Em pares que não são EN→PT-BR, o prompt é genérico: a IA adapta SFX ao padrão do idioma de destino, mantém a caixa do original e o lint acusa palavras do idioma de origem que sobraram.
- O dicionário de SFX (~140 onomatopeias) só vale para EN→PT-BR; nos outros pares quem adapta SFX é a IA.
- O CBZ e o PDF levam a etiqueta do destino (`[EN]`, `[ES]`...) e o `ComicInfo.xml` sai com o idioma e a ordem de leitura certos.

## Um capítulo só, sem empacotar

```bash
python -m kuroko.run PASTA_PAGINAS PASTA_WORK PASTA_SAIDA --provider anthropic [--bible biblia.json] [--lang ja]
```

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `MANGA_TEXTO_ARTE` | `discreto` | texto solto sobre o desenho: `discreto` = não apaga a arte, põe a tradução numa legenda pequena ao lado; `substituir` = apaga (LaMa) e redesenha no lugar |
| `MANGA_FONTE_LEGENDA` | `ComicNeue-Bold.ttf` | fonte da legenda discreta |
| `MANGA_LOCAL_URL` / `MANGA_LOCAL_MODEL` | `http://localhost:11434/v1` / `qwen3:14b` | servidor e modelo do `--provider local` ([detalhes](llm-local.md)) |
| `MANGA_ESC_PROVIDER` | — | `anthropic`: com `--provider local`, só o escalonamento com imagem vai ao Claude |
| `OPENROUTER_API_KEY` | — | chave do OpenRouter (só com `--provider openrouter`) |
| `ANTHROPIC_API_KEY` | — | chave da API do Claude (`--provider anthropic`) |
| `GEMINI_API_KEY` | — | chave grátis do AI Studio (`--provider gemini`) |
| `MANGA_CODEX_MODEL` / `MANGA_CLAUDE_CODE_MODEL` | padrão do Codex / `sonnet` | modelo usado pelos provedores `codex` e `claude-code` |
| `MANGA_CLAUDE_CODE_BUDGET` | — | limite em dólares por pedido do `claude-code` (referência: no plano, nada é cobrado à parte) |
| `KUROKO_LIB` | `~/Kuroko` | biblioteca usada pela interface e pelo servidor MCP |
| `MANGA_LLM_MODELS` | `nvidia/nemotron-3.5-super-vl:free` | modelos do OpenRouter em ordem de preferência, separados por vírgula. O próximo da lista é usado quando o anterior falha |
| `MANGA_LLM_MODEL` | `claude-sonnet-5-5` | modelo do Claude para `--provider anthropic` (tradução dos blocos) |
| `MANGA_LLM_MODEL_ESC` | `claude-opus-5-5` | modelo do Claude no escalonamento (poucos itens duvidosos, com recorte da cena) |
| `MANGA_LLM_EFFORT` | `low` | esforço de raciocínio do Claude |
| `MANGA_CHUNK_ITEMS` | `45` | quantos textos vão em cada pedido à IA |
| `MANGA_TIMEOUT` | `900` | segundos de espera por resposta. Use 60–120 com modelos grátis |
| `MANGA_TRIES` | `2` | tentativas por modelo antes de passar para o próximo |
| `MANGA_RETRY_WAIT` | `8` | espera base entre tentativas (cresce a cada tentativa) |
| `MANGA_SFX_MODO` | `adaptar` | como tratar SFX: `adaptar`, `som` ou `manter` ([SFX](sfx.md)) |
| `MANGA_DEVICE` | `auto` | `auto`, `cuda` (NVIDIA), `dml` (DirectML: AMD/Intel/integrada no Windows), `coreml` (Mac), `rocm` ou `cpu`. Se a GPU falhar, cai para a CPU com aviso ([GPU](instalacao.md#gpu)) |
| `MANGA_DETECTOR` | `onnx` | `torch` usa o detector antigo em PyTorch (precisa de torch e transformers) |
| `MANGA_SRC_LANG` | `en` | idioma de origem (o mesmo que `--lang`) |
| `MANGA_DST_LANG` | `pt-br` | idioma de destino (o mesmo que `--to`) |
| `MANGA_LEITURA` | automático | `rtl` ou `ltr` (o mesmo que `--leitura`) |
| `MANGA_CAIXA` | `alta` | japonês: tradução em MAIÚSCULAS. `normal` mantém a caixa da IA |
| `MANGA_SFX_JA` | `legenda` | SFX japonês: `legenda`, `substituir` ou `manter` ([japonês](japones.md#sfx-em-japonês-manga_sfx_ja)) |
| `MANGA_SFX_PASS` | `1` | `0` desliga a 2ª passada de SFX: mais rápido, mas pode deixar SFX pequeno sem traduzir |
| `MANGA_IMAGENS` | `auto` | `nunca`: a IA só recebe texto, mesmo do balão que não deu para ler |
| `HF_TOKEN` | — | token do Hugging Face, para baixar os modelos sem limite |

## O que sai

```
biblioteca/<Obra>/
  <Obra> - Cap. 029 [PT-BR].cbz           capítulo pronto (ComicInfo.xml: obra, nº, idioma, resumo)
  <Obra> - Cap. 029 [PT-BR] - prova.pdf   original | tradução; vermelho = revisar, laranja = SFX não lido
  biblia.json                             personagens, glossário, resumos e fontes da obra
  ../metricas.csv                         histórico de métricas (uma linha por capítulo)
  capitulos/cap029/
    input/      páginas originais (001.png...)
    work/       001.json (detecção + OCR por página), llm_bloco_*.json (respostas da IA), pendente_*.json
    output/     páginas traduzidas + relatorio.json + metricas.json
```

### relatorio.json

Para cada texto traduzido o relatório traz: texto original, tradução usada, se coube, tamanho da letra, fonte, origem da fonte (bíblia, voto do capítulo ou padrão), tipo de limpeza (cor lisa ou LaMa), confiança, problemas da checagem automática e se precisa de revisão.

## Cache e reexecução

Tudo que custa caro fica salvo em `work/`:

- `001.json`: detecção e OCR da página. Use `--skip-extract` para reaproveitar.
- `llm_bloco_<pág>-<pág>.json`: resposta da IA por bloco. Se o arquivo existe, a API não é chamada de novo.
- `llm_extra_*.json`: textos novos (por exemplo, SFX achados depois) em um bloco que já tinha sido traduzido.

O cache também vale **texto por texto**: se você mudar `MANGA_CHUNK_ITEMS`, os textos que já têm resposta em algum `llm_bloco_*.json` não são pedidos de novo.
Para refazer a tradução de um bloco, apague o `llm_bloco_*.json` dele e rode de novo.

## Dicas

- **Modelo grátis caindo?** Coloque dois ou três em `MANGA_LLM_MODELS` e use `MANGA_TIMEOUT=90 MANGA_TRIES=1`. O lote não trava esperando.
- **Mudou a fonte de uma obra?** Edite `"fonts"` na `biblia.json` (nomes dos arquivos em `kuroko/fonts/`) ou apague essa chave para o Kuroko escolher de novo.
- **Nome de personagem errado?** Corrija no `"glossary"` da `biblia.json`. Os próximos capítulos seguem a correção.
