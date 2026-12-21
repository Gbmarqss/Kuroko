# LLM local (no seu computador)

Dá para rodar a etapa de IA (corrigir o OCR e traduzir) com um modelo aberto no seu PC, sem chave e sem custo por token.
O Kuroko conversa com qualquer servidor que fale a API do OpenAI: [Ollama](https://ollama.com), llama.cpp (`llama-server`), LM Studio, vLLM.

## Vale a pena?

| Tarefa | Modelo pequeno local dá conta? |
|---|---|
| Corrigir OCR em **inglês** ("B-BUT", letra trocada, palavra colada) | **sim**, a partir de ~4B parâmetros |
| Traduzir EN → PT-BR fala simples | sim com 8B; melhor com 12–14B |
| Traduzir **JA → PT-BR** (honoríficos, gíria, termos médicos, contexto entre balões) | só a partir de ~14B, e ainda abaixo do Claude |
| Responder no JSON exigido, com todos os itens do bloco | 8B+ costuma acertar; 4B às vezes esquece itens (eles viram pendentes) |
| Olhar o recorte da imagem (escalonamento) | só modelos com visão (Qwen2.5-VL, Gemma 3); senão vai a 2ª leitura do OCR |

O que mais pesa é a **VRAM da placa de vídeo**. Valores aproximados com quantização Q4:

| Modelo (exemplos) | VRAM | Uso sugerido |
|---|---|---|
| Qwen3 4B, Gemma 3 4B | ~3–4 GB | correção de OCR em inglês |
| Qwen3 8B | ~6 GB | EN → PT-BR completo |
| Gemma 3 12B, Qwen3 14B | ~9–10 GB | EN → PT-BR bom; JA → PT-BR razoável |
| Qwen3 30B-A3B (MoE) | ~18–20 GB (ou RAM + CPU, mais lento) | JA → PT-BR melhor |

Sem GPU funciona, mas um bloco de ~40 falas leva minutos em vez de segundos.

### Notebook sem placa de vídeo (ex.: Ryzen 7 5700U, 16 GB RAM)

A placa integrada (Vega 8) usa a própria RAM e não acelera muito. A velocidade fica limitada pela memória (DDR4):

| Modelo Q4 | RAM usada | Velocidade aprox. | Capítulo de ~350 falas |
|---|---|---|---|
| Qwen3 4B | ~3 GB | 12–15 tokens/s | ~15–20 min |
| Qwen3 8B | ~5–6 GB | 6–9 tokens/s | ~30–40 min |
| Qwen3 14B | ~9–10 GB | 3–4 tokens/s | 1h+ (e aperta os 16 GB com o Windows aberto) |

Nessa máquina, o Claude Haiku 5.5 (`MANGA_LLM_MODEL=claude-haiku-5-5`) sai por cerca de US$ 0,01 por capítulo em inglês e responde em segundos. O modelo local só compensa para uso offline ou para testar.

**Recomendação:** modo híbrido. O modelo local faz o grosso (OCR + tradução) e o Claude só entra no escalonamento dos trechos duvidosos, com imagem. O custo cai para quase zero e a qualidade dos casos difíceis se mantém.

## Como usar (Ollama)

```bash
ollama pull qwen3:14b          # ou qwen3:8b / gemma3:12b, conforme a sua VRAM
ollama serve                   # se não estiver rodando como serviço

python -m kuroko.batch paginas/cap01 --series "Obra" --provider local
```

| Variável | Padrão | Para que serve |
|---|---|---|
| `MANGA_LOCAL_URL` | `http://localhost:11434/v1` | endereço do servidor (llama.cpp: `http://localhost:8080/v1`; LM Studio: `http://localhost:1234/v1`) |
| `MANGA_LOCAL_MODEL` | `qwen3:14b` | nome do modelo no servidor |
| `MANGA_LOCAL_VISION` | `0` | `1` se o modelo aceita imagem (manda o recorte em vez da 2ª leitura do OCR) |
| `MANGA_LOCAL_MAX_TOKENS` | `8192` | limite de resposta por bloco |
| `MANGA_ESC_PROVIDER` | (o próprio local) | `anthropic` para mandar só o escalonamento ao Claude (precisa de `ANTHROPIC_API_KEY` ou `ant auth login`) |
| `MANGA_TIMEOUT` | `900` | segundos por pedido; aumente se roda só na CPU |

Modelos da família Qwen3 "pensam" antes de responder. Se a resposta demorar muito, use a variante sem raciocínio do seu servidor ou um modelo menor.

Se um bloco falhar (JSON quebrado, item faltando), ele vira `pendente_*.json` como nos outros provedores: dá para revisar depois ou reenviar ao Claude ([revisão](revisao.md)).
