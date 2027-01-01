# Instalação

## Windows (instalador)

1. Baixe o `Kuroko-...-instalador.exe` em [versões](https://github.com/Gbmarqss/Kuroko/releases). Windows 10 ou 11 de 64 bits. O arquivo tem 192 MB e o programa ocupa 525 MB.
2. Abra. Se aparecer "O Windows protegeu o computador", é porque o instalador não tem assinatura digital: **Mais informações** → **Executar assim mesmo**.
   Para conferir o arquivo antes, rode `Get-FileHash .\Kuroko-...-instalador.exe` no PowerShell e compare com o `.sha256`.
3. O Kuroko abre numa janela própria. Ela usa o WebView2, que já vem com o Edge; sem ele, abre no Edge ou no Chrome.

Bom saber:

- **Fechar a janela encerra o programa.** Se houver tradução em andamento, ela termina antes; abrir o atalho de novo mostra como está.
- **Primeira tradução**: baixa ~400 MB de modelos, uma vez só.
- **Japonês**: ao abrir uma obra em japonês, a tela oferece instalar o leitor (baixa cerca de 650 MB; reserve 2,5 GB livres).
- **Placa de vídeo**: já vem com DirectML (NVIDIA, AMD, Intel e integradas). Em placa integrada, o processador às vezes é mais rápido: use **Testar velocidade** na tela Início.
- **Atualizar**: instale a versão nova por cima. As obras, as chaves e as configurações ficam; o leitor de japonês precisa ser instalado de novo.
- **Desinstalar**: pelas Configurações do Windows. As obras, em `Kuroko` na sua pasta de usuário, não são apagadas.
- **Deu erro?** O registro fica em `%APPDATA%\kuroko\kuroko.log`.

Para gerar o instalador, veja [`packaging/windows`](../packaging/windows): `montar.py` e depois o Inno Setup.

**Publicar uma versão:** suba o número em `pyproject.toml`, escreva a seção `## 1.2.3` no `CHANGELOG.md` e junte na `main`. O GitHub roda todos os testes, monta e testa o instalador num Windows, cria a tag e publica com essas notas. Se algo falhar, nada é publicado. Sem número novo, nada acontece.

### Atualizar

O Kuroko instalado procura versão nova no GitHub a cada seis horas e mostra um botão no topo. Nada muda sem você clicar: ele baixa o instalador oficial, confere o SHA-256, fecha, troca a versão e abre de novo. Obras, configurações e chaves ficam como estão. Se você usa o leitor de japonês, ele é baixado de novo depois da troca.

A consulta não envia nada sobre você nem sobre suas obras. Para desligar, ponha `"atualizar": false` em `%APPDATA%\kuroko\config.json`. Quem tem a 1.0.0 precisa instalar a próxima à mão uma vez.

## Pelo código: requisitos

- Python 3.11 ou mais novo (testado no 3.11 e no 3.13)
- ~2 GB livres: dependências mais os modelos baixados na primeira execução
- Internet na primeira execução, para baixar do Hugging Face:
  - `ogkalu/comic-text-and-bubble-detector`: detecção de balões e texto
  - `ogkalu/lama-manga-onnx-dynamic`: apagar o texto que está sobre o desenho
  - os modelos de OCR do RapidOCR, que já vêm no pacote pip
- GPU é opcional ([como usar](#gpu)). Tudo roda em CPU; um capítulo de ~25 páginas leva de 5 a 10 minutos na primeira vez e ~30 s nas execuções seguintes, que usam o cache.

## Passo a passo

```bash
git clone https://github.com/Gbmarqss/kuroko.git
cd kuroko
python -m venv .venv
source .venv/bin/activate            # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

### Japonês (`--lang ja`)

O OCR de japonês (manga-ocr) usa PyTorch, que fica fora do núcleo. Instale o extra:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # opcional: torch só CPU, bem menor
pip install -r requirements-ja.txt
```

### GPU

GPU é opcional, mas quem tiver uma pode usar. O detector de balões e a limpeza (LaMa) rodam em
[ONNX Runtime](https://onnxruntime.ai), que aceita várias marcas de placa. Instale o núcleo e depois troque o
`onnxruntime` pelo da sua placa:

| Sua máquina | Comando depois do `pip install -r requirements.txt` | `MANGA_DEVICE` |
|---|---|---|
| NVIDIA (Windows ou Linux) | `pip uninstall -y onnxruntime && pip install onnxruntime-gpu` | `cuda` |
| Windows com AMD, Intel ou placa integrada (Radeon Vega, Intel Iris...) | `pip uninstall -y onnxruntime && pip install onnxruntime-directml` | `dml` |
| Mac com M1/M2/M3... | nada: o `onnxruntime` do Mac já traz CoreML | `coreml` |
| AMD no Linux | `onnxruntime-rocm`, seguindo a [documentação do ROCm](https://onnxruntime.ai/docs/execution-providers/ROCm-ExecutionProvider.html) | `rocm` |
| Sem placa | nada | `cpu` |

Não deixe dois pacotes `onnxruntime*` instalados juntos: eles brigam e o último instalado vence. Por isso o `uninstall` antes.

Com `MANGA_DEVICE=auto` (padrão), o Kuroko usa a melhor aceleração instalada. **Se a GPU falhar** (driver velho, falta
de memória, placa desconectada), ele avisa e continua na CPU, sem perder o lote. O aviso aparece no terminal e no
resumo do capítulo.

Para ver o que a sua máquina tem e quanto cada opção leva por página:

```bash
python -m kuroko.device
```

O OCR continua em CPU (os modelos são pequenos). No japonês, o manga-ocr usa a GPU NVIDIA se o torch instalado
for o com CUDA. A IA de tradução local (`--provider local`) usa a GPU por conta do Ollama/llama.cpp
([LLM local](llm-local.md)).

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
| `[dispositivo] ... falhou ... usando CPU` | a GPU não ativou ou caiu; o capítulo continua na CPU. Rode `python -m kuroko.device` e confira o pacote `onnxruntime*` e o driver |
| `libGL.so.1` não encontrada (Linux) | use `opencv-python-headless`, como no `requirements.txt`, e desinstale `opencv-python` |
