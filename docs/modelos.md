# Modelos de IA

## Quanto custa

A IA recebe **texto**, e imagem só quando o OCR está duvidoso. Um capítulo de ~25 páginas e ~150 balões gasta mais ou menos:

- 4 a 6 pedidos (blocos), mais 1 de escalonamento quando houver;
- ~15–30 mil tokens de entrada e ~10–20 mil de saída.

Com modelos pagos baratos isso fica em **centavos por capítulo**. Para custo zero, rode um modelo no seu computador ([LLM local](llm-local.md)). Os grátis do OpenRouter foram testados abaixo e **não são recomendados**: lentos, instáveis e com erros de tradução.

## Histórico: teste dos modelos grátis do OpenRouter (não recomendado)

Teste feito em dezembro de 2026 com o mesmo trecho em todos os modelos: 35 textos de 3 páginas, com OCR ruim de propósito em alguns itens. Rode o seu com `scripts/bench_openrouter.py`.

| Modelo | Resultado | Tempo | Observação |
|---|---|---|---|
| `prime-intellect/intellect-4:free` | ✅ 35/35 | 211 s | **melhor qualidade**: "M-MAS", concordância certa. Às vezes chuta frase quando o OCR está muito ruim |
| `nvidia/nemotron-3.5-lightning:free` | ✅ 35/35 | 227 s | estável, mas erra mais: deixou "B-BUT", "TODOS OS TESTEMUNHAS", faltou acento |
| `recursive/flint-v1.1:free` | ❌ 0/35 | 1754 s | devolveu os itens vazios |
| `nvidia/nemotron-3-ultra:free` | ❌ | — | erro 400 |
| `z-ai/glm-5.3`, `google/gemma-4-*`, `nvidia/nemotron-3.5-super-vl`, `nemotron-nano-omni`, `openrouter/free` | ❌ | — | 429/503 (sem vaga) durante todo o teste |

**Recomendação para começar de graça:**

```bash
export MANGA_LLM_MODELS="prime-intellect/intellect-4:free,nvidia/nemotron-3.5-lightning:free"
export MANGA_TIMEOUT=120 MANGA_TRIES=1
```

Quando os dois falham, o bloco fica pendente ([revisão](revisao.md)) e o lote segue.

### Limites e privacidade do plano grátis

- 50 pedidos por dia, ou 1000 por dia com US$ 10 de crédito na conta.
- Nos modelos grátis, o provedor pode usar seus prompts para treino. Para material licenciado, desligue isso em *Settings → Privacy* no OpenRouter ou use um modelo pago.

## Modelos sem visão

Alguns modelos (por exemplo `intellect-4` e `nemotron-3.5-lightning`) não aceitam imagem. O Kuroko consulta a lista de modelos do OpenRouter e, para esses, troca o recorte por uma **2ª leitura do OCR** feita com outro pré-processamento (ampliação 3x + binarização).

## Anthropic (Claude)

```bash
export ANTHROPIC_API_KEY=...
python -m kuroko.batch paginas/cap29 --series "Obra" --provider anthropic
```

Esforço em `MANGA_LLM_EFFORT` (`low` costuma bastar).

| Etapa | Modelo padrão | Variável | Preço (entrada/saída por 1M tokens) |
|---|---|---|---|
| Blocos do capítulo (só texto) | Claude Sonnet 5.5 | `MANGA_LLM_MODEL` | US$ 2 / US$ 10 |
| Escalonamento (até 20 itens duvidosos, com recorte da cena) | Claude Opus 5.5 | `MANGA_LLM_MODEL_ESC` | US$ 4 / US$ 20 |

O Sonnet dá conta de traduzir texto curto em JSON pela metade do preço do Opus. O Opus fica para os poucos casos difíceis: quem está falando, ironia, OCR ruim. Para usar um modelo só, ponha o mesmo nome nas duas variáveis.
