# Métricas de cada tradução

Ao terminar cada capítulo, o Kuroko mostra um resumo no terminal e grava os números em arquivo.

## Resumo no terminal

```
┌─ Resumo Obra — Cap. 28
│ Páginas 27 · balões 189 · textos 225 (fala 190, livre/SFX 35; +0 SFX na 2ª passada, 7 não lidos)
│ OCR: confiança média 0.792 · 30 leituras suspeitas · 15 sem leitura
│ IA: 6 pedidos agora (0 blocos do cache, 0 pendentes) · tokens agora 41,210 entrada / 18,904 saída · total com cache 41,210 / 18,904
│     resolvidos sem IA 12 · recortes de imagem 10 · escalados 4 · modelos {'prime-intellect/intellect-4:free': 6}
│ Correções da IA: OCR corrigido em 54/225 textos (24.0%, mudança média 19.3% dos caracteres) · 3 que o OCR não leu · mantidos 11 · reprovados no lint 0
│ SFX: 7 pelo dicionário PT-BR · 0 mantidos · 1 adaptados pela IA
│ Resultado: 214 traduzidos · 212 couberam · 3 com versão curta · 2 para revisar
│ Máquina: 312.4s (deteccao_ocr 251.0s · ia 40.2s · fontes 0.5s · limpeza_diagramacao 21.0s) · CPU 690s · RAM pico 1698 MB · GPU RTX 3060 · uso médio 41% (pico 97%) · VRAM pico 2210 MB
└─
```

<sub>Exemplo ilustrativo: a linha de IA e a de máquina mudam com o modelo e o hardware.</sub>

Em lote com mais de um capítulo, no final aparece também a soma do lote.

## O que cada número quer dizer

| Grupo | Campo | Significado |
|---|---|---|
| **Detecção** | balões, textos | o que o detector achou. "fala" = texto em balão; "livre/SFX" = texto fora de balão |
| | SFX na 2ª passada | SFX que só a [passada extra](arquitetura.md#2-sfx-pequeno-sfxpy) encontrou |
| | não lidos | detector viu texto, OCR não leu (laranja no PDF de prova) |
| **OCR** | confiança média | média da nota do RapidOCR (0–1) |
| | leituras suspeitas | textos com palavra inexistente ou nota baixa, que ganharam uma 2ª leitura antes de ir para a IA |
| **IA** | pedidos agora / tokens agora | o que foi **gasto nesta execução** |
| | blocos do cache | blocos que já tinham resposta e **não gastaram nada** |
| | total com cache | tokens de agora + os que os blocos do cache custaram quando foram gerados |
| | respostas inválidas | o modelo respondeu, mas sem JSON válido. Os tokens foram gastos mesmo assim |
| | recortes de imagem | imagens enviadas (cada uma custa ~100–350 tokens) |
| | escalados | textos que foram para a 2ª consulta com recorte da cena |
| **Correções da IA** | OCR corrigido | textos em que a IA mudou a leitura do OCR, e quanto mudou em média (% de caracteres) |
| | que o OCR não leu | textos que o OCR deixou vazios e a IA leu pelo recorte |
| | mantidos | textos que a IA decidiu não traduzir (logo, crédito, japonês) |
| | reprovados no lint | traduções com inglês que sobrou, caixa errada etc. |
| **SFX** | dicionário / IA / mantidos | ver [SFX](sfx.md) |
| **Resultado** | couberam, versão curta, para revisar | encaixe na página e o que vai circulado no PDF |
| **Máquina** | tempo por etapa | `deteccao_ocr`, `ia`, `fontes`, `limpeza_diagramacao` |
| | CPU, RAM pico | tempo de CPU do processo e maior uso de memória |
| | GPU | modelo da placa, uso médio e pico (%), VRAM pico, potência média (W) |

## Arquivos

- `biblioteca/<Obra>/capitulos/capNNN/output/metricas.json`: tudo do capítulo, com mais detalhes que o resumo.
- `biblioteca/metricas.csv`: **histórico**, uma linha por capítulo traduzido, de todas as obras. Abre no Excel ou no Google Sheets para comparar modelos, máquinas e custo ao longo do tempo.

Colunas do CSV: `data, obra, capitulo, paginas, baloes, textos, sfx_2a_passada, pedidos_ia, tokens_in, tokens_out, tokens_in_total, tokens_out_total, ocr_corrigido_pct, escalados, traduzidos, para_revisar, segundos, device, gpu_uso_medio_pct, vram_pico_mb, ram_pico_mb`.

## GPU

- O detector e o LaMa (ambos ONNX Runtime) usam a GPU quando ela existe: NVIDIA (CUDA), qualquer placa DirectX 12 no Windows (DirectML), Mac (CoreML) ou AMD no Linux (ROCm). O OCR roda em CPU.
- `MANGA_DEVICE=auto` (padrão), `cuda`, `dml`, `coreml`, `rocm` ou `cpu` (força a CPU, útil para comparar).
- A linha "Máquina" do resumo diz onde cada etapa rodou de fato (`roda em: deteccao GPU (DirectML) · limpeza CPU...`) e mostra com ⚠ se alguma GPU falhou e caiu para a CPU. O uso e a VRAM medidos só aparecem em NVIDIA (via `nvidia-smi`).
- Diagnóstico rápido: `python -m kuroko.device`.
- Uso e VRAM vêm do `nvidia-smi`, lido a cada 0,5 s em segundo plano. Sem `nvidia-smi`, aparece só o pico de VRAM do PyTorch.
- Qual pacote instalar para cada placa: [instalação → GPU](instalacao.md#gpu).

## Como estimar custo

A interface já mostra a previsão antes de traduzir e o gasto depois. Ela usa os seus capítulos já traduzidos com o mesmo modelo; sem histórico, a média de tokens por página. `usd` (nesta execução) e `usd_total` (com o cache) ficam em `output/metricas.json` quando o preço é conhecido: tabela da Anthropic em `kuroko/custo.py` e o valor informado pelo OpenRouter.

Para outro modelo, multiplique `tokens_in_total` e `tokens_out_total` pelo preço por milhão de tokens.
Em modelos `:free` o custo é zero. O que conta ali é o limite de pedidos por dia, e `pedidos_ia` mostra quantos você usou.
