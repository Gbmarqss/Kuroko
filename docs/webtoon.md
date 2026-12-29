# Webtoon e manhwa (tira contínua)

O Kuroko trata o episódio como **uma tira só**, mesmo que ele venha em dezenas de arquivos.

```bash
python -m kuroko.batch episodio/cap01 --series "Minha Webtoon" --formato tira               # inglês
python -m kuroko.batch episodio/cap01 --series "Minha Manhwa" --formato tira --lang ko      # coreano
```

Na interface, o formato é escolhido ao criar a obra. No automático, ele sai do tamanho das imagens do primeiro
capítulo, e dá para trocar na tela da obra. A troca vale para os capítulos ainda não traduzidos.

## O que muda em relação à página

| Etapa | O que acontece |
|---|---|
| **Entrada** | Quem fatia o episódio costuma cortar em altura fixa, no meio de balão. Antes de ler, o Kuroko emenda os arquivos e muda esses cortes para um lugar sem texto. Nenhum pixel se perde. Os arquivos recebidos ficam em `capitulos/capNNN/original/` |
| **Arquivo muito alto** | Uma imagem única de 15.000 px vira blocos menores, sempre cortados fora de balão |
| **Detecção** | Roda em fatias com sobreposição, na resolução cheia. O que aparece em duas fatias vira um só |
| **Leitura** | Da esquerda para a direita (mude com `--leitura rtl`) |
| **Fundo** | Balão preto, colorido ou em degradê é apagado refazendo a cor do fundo, e a tradução mantém a cor e o contorno da letra original |
| **Editor** | Zoom **Largura** e vista **Celular** (`C`): o episódio inteiro numa coluna de 390 px, como o leitor vai ver. Clique num bloco para editar |
| **Exportar** | Além do CBZ e do PDF, fatias em JPG prontas para a plataforma |

## Fatias para publicar

Em **Exportar → Fatiar para publicar**. O corte procura primeiro o espaço liso entre os quadros e não passa por cima
de balão nem da tradução. Se um balão for mais alto que a fatia inteira, o Kuroko corta e avisa.

| Saída | Tamanho |
|---|---|
| **WEBTOON** | até 800 × 1280 px, 2 MB por imagem; avisa se passar de 100 imagens ou 20 MB no episódio |
| **Fatias 720** | 720 × até 1000 px |
| **Fatias 760** | 760 × até 1000 px |

Confira os limites no site da plataforma antes de enviar: eles mudam.

## Coreano

O OCR é o PP-OCRv5 coreano, lido linha a linha. Em balões de teste gerados por computador (32 falas, 3 combinações de
cor, 2 tamanhos) ele acertou de 93% a 99% das letras. **Ainda não foi medido em manhwa de verdade**, então confira a
leitura no editor. A IA recebe o texto lido e corrige o que estiver errado pelo contexto.

## Limites conhecidos

- Letra que encosta no contorno do balão pode sobrar, porque o contorno é protegido.
- Título desenhado sobre foto não é apagado: a tradução sai numa legenda pequena ([por quê](sfx.md)).
- Se as imagens de um episódio têm larguras diferentes, as mais estreitas ganham borda até a largura da maior.
