# Instalação

## Requisitos

- Python 3.10 ou mais novo (testado no 3.13)
- ~2 GB livres: dependências mais os modelos baixados na primeira execução
- Internet na primeira execução, para baixar do Hugging Face:
  - `ogkalu/comic-text-and-bubble-detector`: detecção de balões e texto
  - `ogkalu/lama-manga-onnx-dynamic`: apagar o texto que está sobre o desenho
  - os modelos de OCR do RapidOCR, que já vêm no pacote pip
- GPU é opcional. Tudo roda em CPU; um capítulo de ~25 páginas leva de 5 a 10 minutos na primeira vez e ~30 s nas execuções seguintes, que usam o cache.

## Passo a passo

```bash
git clone https://github.com/Gbmarqss/kuroko.git
cd kuroko
python -m venv .venv
source .venv/bin/activate            # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

### Só CPU, instalação menor

O `torch` padrão do pip pode vir com CUDA (~2 GB). Para a versão só de CPU, instale o torch antes do resto:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

### Com GPU (NVIDIA)

Instale o `torch` com CUDA seguindo <https://pytorch.org/get-started/locally/> e depois o `requirements.txt`.
O detector usa a GPU automaticamente se o torch enxergar uma.

## Chaves de API

A tradução precisa de um provedor de LLM. Escolha um:

| Provedor | Variável | Observação |
|---|---|---|
| LLM local | — | Ollama/llama.cpp no seu PC, sem custo ([detalhes](llm-local.md)) |
| OpenRouter | `OPENROUTER_API_KEY` | não recomendado: os grátis foram testados e não deram conta |
| Anthropic (Claude) | `ANTHROPIC_API_KEY` | `--provider anthropic`; melhor qualidade |

Copie `.env.example` para `.env`, preencha e carregue no terminal:

```bash
set -a; source .env; set +a
```

> Nunca faça commit do `.env`: ele já está no `.gitignore`.

## Conferindo a instalação

Gere a página de demonstração e rode o pipeline nela. A tradução dessa página já vem pronta no repositório, então não gasta API:

```bash
python docs/demo/gerar_pagina_demo.py docs/demo/paginas/cap1
mkdir -p "docs/demo/lib/Kuroko Demo/capitulos/cap001/work"
cp docs/demo/llm_bloco_001-001.json "docs/demo/lib/Kuroko Demo/capitulos/cap001/work/"
python -m kuroko.batch docs/demo/paginas/cap1 --series "Kuroko Demo" --lib docs/demo/lib
```

Deve terminar com `[ok] 1 páginas, 6 textos traduzidos` e criar o CBZ em `docs/demo/lib/Kuroko Demo/`.

## Problemas comuns

| Sintoma | Causa / solução |
|---|---|
| `KeyError: 'OPENROUTER_API_KEY'` | a variável não foi exportada no terminal atual |
| Download do Hugging Face lento ou com limite | crie um token grátis em huggingface.co e `export HF_TOKEN=...` |
| `HTTP 429` / `503` no OpenRouter | modelo grátis sem vaga. O bloco vira `pendente_*.json`; tente outro modelo ou mais tarde ([revisão](revisao.md)) |
| `libGL.so.1` não encontrada (Linux) | use `opencv-python-headless`, como no `requirements.txt`, e desinstale `opencv-python` |
