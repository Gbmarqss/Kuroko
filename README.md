# Kuroko 黒子

**Tradutor automático de mangá EN → PT-BR que limpa os balões e diagrama o texto traduzido na página.**

No teatro japonês, os *kuroko* são os ajudantes vestidos de preto que mexem no palco sem o público notar.
A ideia é essa: uma tradução que parece que sempre esteve ali.

![Original, detecção e tradução lado a lado](docs/img/demo.png)

<sub>Página de demonstração desenhada do zero por script (`docs/demo/`). Nenhuma obra de terceiros é usada aqui.</sub>

---

## O que ele faz

| Etapa | Como | Usa IA? |
|---|---|---|
| Acha balões, falas e textos soltos | detector [`ogkalu/comic-text-and-bubble-detector`](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) (RT-DETR) | não (modelo local) |
| Acha SFX pequeno, inclinado ou contornado | 2ª passada em blocos ampliados + OCR em 9 ângulos com votação | não |
| Adapta SFX ao padrão BR (não ao pé da letra) | dicionário de ~140 onomatopeias + regra no prompt ([detalhes](docs/sfx.md)) | não |
| Lê o texto | inglês: RapidOCR (PaddleOCR em ONNX) + dicionário para conferir e reler o suspeito; japonês: [manga-ocr](https://github.com/kha-white/manga-ocr) (vertical, furigana) | não |
| Corrige o OCR e traduz | LLM só com **texto**, em blocos; recorte da imagem só para trechos duvidosos | **sim** (barato) |
| Confere a tradução | regras: inglês que sobrou ("B-BUT"), caixa alta, tradução vazia | não |
| Escolhe a fonte | compara o traço das letras com 41 fontes livres; no máximo 3 fontes por capítulo, iguais em toda a obra | não |
| Apaga o original | cor lisa no balão; [LaMa](https://huggingface.co/ogkalu/lama-manga-onnx-dynamic) no texto sobre desenho (o SFX japonês fica) | não (modelo local) |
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
pip install -r requirements.txt
```

Na primeira execução são baixados ~400 MB de modelos do Hugging Face (detector, LaMa e OCR). Depois ficam em cache.

Detalhes, GPU e problemas comuns: [docs/instalacao.md](docs/instalacao.md).

## Uso

1. Coloque as páginas de cada capítulo numa pasta cujo nome **termina no número do capítulo**:
   ```
   paginas/cap29/001.png, 002.png, ...
   paginas/cap29.1/...
   ```
2. Configure a chave do provedor de IA. Pode ser [OpenRouter](https://openrouter.ai), que tem modelos grátis, ou a API do Claude:
   ```bash
   export OPENROUTER_API_KEY="sua-chave"
   export MANGA_LLM_MODELS="prime-intellect/intellect-4:free,nvidia/nemotron-3.5-lightning:free"
   ```
3. Rode:
   ```bash
   python -m kuroko.batch paginas/cap29 paginas/cap29.1 --series "Nome da Obra"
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
- [Uso e configuração](docs/uso.md)
- [Revisão humana (ou por IA) dos pendentes](docs/revisao.md)
- [SFX: por que não traduzir ao pé da letra](docs/sfx.md)
- [Métricas: tokens, GPU e quanto a IA corrigiu](docs/metricas.md)
- [Como funciona por dentro](docs/arquitetura.md)
- [Modelos de IA: custo, qualidade e comparativo dos gratuitos](docs/modelos.md)
- [Japonês → PT-BR](docs/japones.md)
- [Fontes incluídas e licenças](fonts/FONTES.md)

## Limitações conhecidas

- Traduz de **inglês** e de **japonês** (`--lang ja`, [detalhes](docs/japones.md)). O japonês ainda é recente: SFX desenhado sai como legenda ao lado, não redesenhado.
- SFX desenhado à mão, com retícula dentro das letras, às vezes não é lido. Ele sai em laranja no PDF de prova ("SFX? não lido").
- Os modelos grátis do OpenRouter caem com frequência (erros 429/503). O lote não trava: o bloco vira `pendente_*.json` para revisar depois.

## Uso responsável

O Kuroko é uma ferramenta. Use-o só com obras que você tem direito de traduzir: licenciadas, próprias ou com autorização do detentor dos direitos. Não suba páginas de terceiros para este repositório.
