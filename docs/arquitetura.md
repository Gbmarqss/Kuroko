# Como funciona por dentro

```
páginas ─► tira (só webtoon) ─► detect ─► sfx (2ª passada) ─► ocr ─► llm (texto) ─► lint ─► escalonamento (recorte) ─►
           fontmatch ─► render (limpa + diagrama) ─► qa ─► CBZ + PDF de prova + bíblia
```

| Módulo | Responsabilidade |
|---|---|
| `kuroko/detect.py` | detector RT-DETR em ONNX: `bubble` (balão), `text_bubble` (texto em balão), `text_free` (texto solto/SFX) |
| `kuroko/andamento.py` | avisa etapa e contagem da tradução e calcula porcentagem e tempo que falta para a interface |
| `kuroko/modelos.py` | baixa e abre os modelos ONNX sem depender de atalhos; arquivo estragado é baixado de novo |
| `kuroko/device.py` | escolhe onde cada modelo ONNX roda (CUDA, DirectML, CoreML, ROCm ou CPU) e cai para a CPU se a GPU falhar |
| `kuroko/extract.py` | junta detecção e OCR por página, coloca em ordem de leitura e grava `work/NNN.json` |
| `kuroko/sfx.py` | 2ª passada: detector em blocos ampliados 2x, linhas do OCR, leitura em 9 ângulos (normal e invertida) com votação |
| `kuroko/linhas.py` | acha as linhas do balão pela tinta do desenho, para nenhuma se perder na leitura |
| `kuroko/ocr.py` | RapidOCR, notas de qualidade, separação de palavras grudadas, releitura do que for suspeito |
| `kuroko/llm.py` | monta os pedidos, chama o provedor, guarda o cache por bloco, marca pendentes, faz a checagem `lint` e o escalonamento |
| `kuroko/fontmatch.py` | identifica fonte e estilo (cor, contorno) comparando o traço das letras |
| `kuroko/documento.py` | modelo do capítulo: páginas soltas ou tira contínua (webtoon), coordenadas e recorte entre arquivos |
| `kuroko/tira.py` | webtoon: tira os cortes de entrada de cima dos balões e gera as fatias de saída por plataforma ([webtoon](webtoon.md)) |
| `kuroko/ocr_ko.py` | OCR de coreano, linha a linha |
| `kuroko/fundo.py` | fundo de qualquer cor ou em degradê: apaga o texto sem mancha e descobre a cor da letra |
| `kuroko/texto.py` | mede e desenha letras com HarfBuzz + FreeType: mesma largura, ligatura e kerning em Windows, Mac e Linux |
| `kuroko/render.py` | máscara do texto, limpeza (cor lisa ou LaMa), área útil do balão, diagramação automática ou na moldura escolhida |
| `kuroko/desenho.py` | desenha uma página inteira a partir do que foi lido, traduzido e editado; usado pelo capítulo e pelo editor |
| `kuroko/quebra.py` | quebra de linha: respeita o Enter da pessoa, equilibra as linhas e separa sílabas em último caso |
| `kuroko/limpa.py` | camada limpa (página sem os textos) guardada em `work/limpa/`; redesenhar não limpa de novo |
| `kuroko/biblia.py` | resumos da obra, um por capítulo; a IA recebe só os dos capítulos anteriores |
| `kuroko/memoria.py` | estilo da obra, correções da pessoa como exemplo no pedido e troca de termo nos capítulos ([memória](#memória)) |
| `kuroko/custo.py` | preço por modelo, previsão antes de traduzir e páginas que ainda precisam da IA |
| `kuroko/qa.py` | checagens finais: transbordo, letra pequena, sobreposição |
| `kuroko/proof.py` | PDF de prova original \| tradução com marcações |
| `kuroko/run.py` | executa um capítulo de ponta a ponta |
| `kuroko/batch.py` | lote de capítulos, biblioteca por obra, CBZ com `ComicInfo.xml` |
| `kuroko/provedores.py` | provedores sem chave do Kuroko: Claude Code e Codex CLI oficiais (subprocesso sem ferramentas), Gemini ([IA sem chave](ia-sem-chave.md)) |
| `kuroko/duvidas.py` | por que conferir um texto: regras da [fila de revisão](revisao.md#fila-de-revisão), usadas pelo editor, pela lista de capítulos e pela tela de exportar |
| `kuroko/prova.py` | [prova para o cliente](prova.md): a tela que ele abre, o arquivo e a leitura da resposta |
| `kuroko/atualizar.py` | versão nova no Windows: consulta o GitHub, baixa, confere e chama o instalador |
| `kuroko/licenca.py` | confere, sem internet, a chave do Kuroko Pro; desligado enquanto não há chave pública gravada (`scripts/licencas.py` cria e emite) |
| `kuroko/link.py` | link ao vivo da prova: servidor separado, que só conhece as provas, e o túnel até a internet |
| `kuroko/revisao.py` | edições humanas (`work/revisao.json`): texto, forma, estado, comentários, QC, histórico e desfazer; aplicadas por cima da IA |
| `kuroko/edicao.py` | caixas criadas, juntadas, divididas e apagadas, e o pincel; a página "efetiva" que as outras etapas usam |
| `kuroko/paginas.py` | mover, apagar, acrescentar e trocar páginas, levando junto tudo o que se sabe delas |
| `kuroko/estudio.py` | o que o editor pede ao processo dele: redesenhar uma página, ler uma caixa nova e gravar o PSD |
| `kuroko/psd.py` | grava páginas em PSD com camadas e texto editável, sem biblioteca extra ([formato](#psd-em-camadas)) |
| `kuroko/roteiro.py` | roteiro em Word e CSV, na ida e na volta, e o glossário em CSV |
| `kuroko/janela.py` | o programa instalado: servidor sem terminal, janela própria e encerramento quando ela fecha ([como](#programa-instalado)) |
| `kuroko/visor.py` | a janela do Windows (WebView2) |
| `kuroko/config.py` | pasta da biblioteca e chaves no cofre do sistema (ou arquivo 0600) |
| `kuroko/login.py` | login do OpenRouter pelo navegador (OAuth PKCE) |
| `kuroko/mcp.py` | servidor MCP: o Claude Code do usuário lista, responde e redesenha os blocos pendentes |
| `kuroko/app.py`, `kuroko/web/` | interface: API local (FastAPI, só 127.0.0.1) e editor no navegador ([interface](interface.md)) |
| `kuroko/importar.py` | acha a obra e o número do capítulo pelos nomes dos arquivos e pastas; só lê nomes, não abre nada |
| `kuroko/fila.py` | fila de tarefas, uma por vez, gravada em `fila.json` na pasta de configuração |
| `kuroko/operario.py` | processo que fica ligado com os modelos carregados e executa as tarefas da fila |
| `kuroko/sfx_br.py` | política de SFX: dicionário som/descritivo PT-BR e modos ([SFX](sfx.md)) |
| `kuroko/economia.py` | o que se resolve sem IA, quando vale mandar imagem, quanto cabe no balão e o formato da resposta |
| `kuroko/encaixe.py` | tamanho da letra e quebras escolhidos juntos, dentro da forma do balão |
| `kuroko/reticula.py` | balão com pontinhos, listras ou granulado: contorno e reconstrução da textura |
| `kuroko/metrics.py` | tempo por etapa, tokens, CPU/RAM/GPU, contagens, resumo e histórico CSV ([métricas](metricas.md)) |

## 1. Detecção

O modelo [`ogkalu/comic-text-and-bubble-detector`](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) roda com limiar 0.2.
Imagem mais alta que 1,75× a largura é lida em fatias com sobreposição, e as detecções partidas na emenda são juntadas.
Uma detecção fraca (< 0.4) só fica se o OCR ler uma palavra real nela. Caixas duplicadas são unidas.
A ordem de leitura é a do mangá: faixas de cima para baixo e, em cada faixa, da direita para a esquerda.

## 2. SFX pequeno (`sfx.py`)

Texto pequeno ou inclinado costuma escapar da detecção na página inteira. A 2ª passada:

1. divide a página em blocos de 600 px (com sobreposição), amplia 2x e roda o detector de novo;
2. roda a detecção de linhas do OCR em faixas;
3. descarta o que encosta em texto já encontrado e junta as caixas vizinhas;
4. lê cada candidato direto; se a leitura falhar, tenta 9 ângulos (−75° a 75°), com a imagem normal e invertida (letra branca contornada), e fica com o texto que mais se repete;
5. recorta a caixa final **só em volta das letras latinas**, para que o SFX japonês ao lado não seja apagado;
6. se o detector tem certeza mas nada foi lido, e a região tem "manchas do tamanho de letra", marca como `sfx_suspeitos` para conferir no olho.

## 3. OCR

RapidOCR (modelos do PaddleOCR em ONNX). O balão é lido linha por linha: `linhas.py` acha as linhas pela tinta e o modelo só reconhece cada uma.
O detector de linhas do próprio RapidOCR perdia as curtas ("LET'S", "AT", o "I" sozinho), e a IA recebia a frase quebrada. Ele continua
como segunda leitura, em recortes ampliados, quando a primeira sai estranha (texto torto ou sobre o desenho).
Frase deitada na lateral da página é lida virando o recorte; a tradução sai no mesmo sentido.
Toda leitura passa pelo `wordfreq`: palavra inexistente em inglês indica erro de OCR. Nesse caso, a leitura é refeita com 4 pré-processamentos (margem e escala) e fica a que tem mais palavras reais.
Palavras grudadas ("FOUNDIT") são separadas por programação dinâmica sobre a frequência das palavras. Nomes japoneses em romaji não são quebrados.
Legenda de uma linha muito larga (mais de 7× a altura) que volta vazia é lida em partes, cortadas entre as palavras.

### Japonês

Com `--lang ja`, o OCR é o [manga-ocr](https://github.com/kha-white/manga-ocr), um modelo treinado em mangá. Ele lê o bloco inteiro de uma vez (colunas verticais, furigana) e não devolve caixa por linha nem confiança. A confiança é estimada pela quantidade de caracteres japoneses lidos. A 2ª passada de SFX e a releitura por dicionário não se aplicam ([japonês](japones.md)).

## 4. IA só em texto

O capítulo vai em **blocos** de páginas (`MANGA_CHUNK_ITEMS` textos por bloco). Cada bloco leva:

- o OCR de cada texto com id, tipo e confiança;
- a bíblia da obra (glossário, resumos dos últimos capítulos);
- as traduções do bloco anterior, para manter a continuidade;
- **quanto cabe** em cada balão apertado ("cabe 40"), para a tradução já nascer do tamanho certo;
- **a 2ª leitura do OCR**, em texto, quando a primeira tem palavra estranha;
- **o recorte da imagem** (no máximo 384 px) só do balão que nenhuma das duas leituras resolveu. Página inteira nunca vai.

O que não precisa de tradutor nem é pedido (`economia.py`): pontuação, texto em ideogramas num capítulo em inglês e mancha sem letra. `MANGA_IMAGENS=nunca` desliga todo envio de imagem.

A resposta segue um JSON Schema enxuto: a tradução de cada texto e, em listas à parte, só as exceções (fica de fora, é SFX, leitura corrigida, versão curta, dúvida), mais glossário e resumo. `economia.expandir` completa os campos antes de gravar.

### Checagem automática (`lint`)

Sem IA. Procura inglês que sobrou na tradução, caixa diferente do original e tradução vazia. O que falhar tem a confiança reduzida e vai para o escalonamento.

### Escalonamento

No máximo 20 textos por capítulo vão para uma 2ª consulta, os que a IA marcou como dúvida visual, com o **recorte da cena** (no máximo 512 px), e os reprovados no lint, só com texto.

## 5. Fonte

As letras do original são recortadas, binarizadas e comparadas com cada fonte da biblioteca (`kuroko/fonts/`) desenhando o mesmo texto: espessura do traço, proporção e forma.
Cada tipo de texto (fala, narração, texto contornado) usa **uma fonte por capítulo**, a mais votada. As falas só podem usar fontes de leitura fácil. A escolha é gravada na bíblia e repetida nos capítulos seguintes.

## 6. Limpeza e diagramação

- **Balão:** apaga o retângulo do texto dentro do miolo branco do balão. Traços escuros que saem do retângulo (arte, contorno) ficam.
- **Fundo escuro, colorido ou em degradê:** a cor do fundo é aproximada por uma superfície suave; o que se afasta dela é letra e é trocado por ela. O contorno do balão e o que está atrás dele não são tocados.
- **Texto sobre desenho:** a máscara pega as letras (escuras, ou brancas contornadas) e o [LaMa de mangá](https://huggingface.co/ogkalu/lama-manga-onnx-dynamic) reconstrói a arte por baixo.
- **Encaixe:** área real do balão (não o retângulo), tamanho da letra igual ao do original e quebra de linha equilibrada. `encaixe.py` escolhe tamanho, número de linhas e quebras juntos, pelo menor custo. Usa a versão curta se a completa não couber bem.
- **Retícula:** `reticula.py` acha o contorno do balão com pontinhos ou listras e refaz o desenho atrás das letras copiando pedaços do próprio balão.
- **Vertical:** uma palavra curta numa caixa alta e estreita ("AAH!") é empilhada uma letra por linha.
- **SFX repetido** ("BONK BONK BONK" espalhado): cada palavra vai no lugar da sua.

## 7. Bíblia da obra

`biblioteca/<Obra>/biblia.json` acumula de um capítulo para o outro:

```json
{"series": "...", "glossary": [{"term": "...", "pt": "..."}],
 "summaries": [{"cap": "001", "resumo": "..."}, {"cap": "002", "resumo": "..."}], "fonts": {"dialogue": "ComicRelief-Bold.ttf", ...},
 "estilo": {"tratamento": "voce", "honorificos": "adaptar", "recado": "..."}}
```

Se alguém mexer no glossário ou no estilo enquanto um capítulo é traduzido, vale o que a pessoa gravou, mais os termos novos do capítulo.

### Memória

O que a pessoa decide entra nos próximos pedidos à IA, sem treino e sem mandar nada a mais para fora:

- **Estilo da obra**: vira regra no pedido e é conferido no `lint`. O estilo do dia do pedido fica gravado no bloco: mudar depois não faz o que já foi respondido voltar para a IA (nem gastar de novo).
- **Correções**: as últimas 12 traduções trocadas à mão na obra (original, versão da IA, versão da pessoa) vão como exemplo. São lidas de `revisao.json` na hora, então desfazer uma edição também tira o exemplo.
- **Termos**: quando a única troca numa frase é a de um termo do glossário, o editor pergunta se vale para a obra toda. A comparação é feita por código, sem IA.

## 8. Webtoon

Cada arquivo continua sendo um bloco com balões inteiros, então as outras etapas são as mesmas da página. O que garante
isso é `tira.preparar`: ele só roda o detector em volta dos cortes que não caem em área lisa, muda o corte para o lugar
livre mais perto e confirma que ali não há balão. É seguro interromper (a troca de pastas é retomada) e rodar de novo.

## 9. Fila e processo de tradução

A interface não traduz: ela põe a tarefa na fila e um segundo processo (`kuroko.operario`) executa. Ele fica ligado entre uma tarefa e outra, então os modelos são carregados uma vez só. É refeito quando:

- a tarefa é cancelada;
- a chave ou o modelo da IA muda;
- ele passa 10 minutos parado (`KUROKO_OCIOSO`, em segundos), para devolver a memória.

O editor tem um segundo processo igual, só dele. Assim uma página é redesenhada em menos de um segundo mesmo com uma tradução
longa rodando. Os dois nunca mexem no mesmo capítulo ao mesmo tempo.

CBZ e PDF são mantidos em dia por esse segundo processo (`estudio.arquivos`): cada edição que muda o desenho soma um em `mudou`, no
`revisao.json`, e a página é redesenhada quando esse número difere do guardado em `work/desenho.json`. Não passa pela fila nem pela IA.
Capítulo de versão antiga, sem essas marcas, passa uma vez pelo redesenho completo (`--ia nada`).
Ao redesenhar uma página, o PDF de prova é refeito 3 segundos depois da última edição, para não atrasar o editor.

Se o programa fechar no meio, a tarefa volta como **interrompida**. O botão **Continuar** segue do capítulo em que parou e aproveita o que já foi lido e traduzido. Nada recomeça sozinho, porque pode gastar a cota da sua IA.

## 10. Edições

O que foi lido (`work/NNN.json`) e o que a IA respondeu (`work/respostas.json`) nunca são alterados pelo editor. As edições são
uma camada à parte (`work/revisao.json`), e a página final é sempre a soma das três coisas. Por isso desfazer volta exatamente ao
texto da IA, e redesenhar não precisa dela. Os passos do desfazer ficam em `work/desfazer.json`.

O CBZ e o PDF não são refeitos a cada edição: a tela Exportar compara as datas e avisa.

### PSD em camadas

Um arquivo por página; na tira contínua, as páginas seguidas vão juntas até 30.000 px, o limite do formato. De baixo
para cima: **Original**, **Limpeza** (só os remendos, o resto é transparente) e o grupo **Textos**, com uma camada
editável por fala. Fonte, tamanho, entrelinha, cor e giro vão no próprio texto, e o contorno vai no efeito Traçado.
Cada camada também leva o desenho pronto, então a página abre igual mesmo sem as fontes, que vão no `.zip` com as licenças.

### Roteiro que volta

Cada linha tem um código (`001#3`: página e número do texto). Na volta, o original da linha é conferido com o da página.
Se não bate, porque as páginas mudaram de lugar, o texto é procurado pelo original; se ele não existe ou aparece mais de
uma vez, a linha é mostrada como "sem lugar" em vez de ir para o balão errado. Linha sem tradução não apaga nada.

## 11. Programa instalado

O instalador do Windows leva o Python oficial embutido, as versões travadas em `packaging/windows/travado.txt` e o Kuroko como um pacote comum. Não há executável "congelado": os processos de tradução e o `pip` (usado pelo leitor de japonês) funcionam como numa instalação normal.

O atalho roda `pythonw -m kuroko.janela`. A página mantém uma conexão aberta em `/api/vivo`; sem nenhuma por 15 s e sem tarefa em andamento, o servidor encerra. Um segundo clique no atalho encontra o servidor pela porta (8765 em diante) e só traz a janela para a frente.

A janela é um processo à parte, `kuroko.visor`: WebView2 (o motor do Edge, que já vem no Windows) dentro de uma janela do próprio Kuroko. No modo aplicativo do Edge, o ícone da barra de tarefas é o de 16 px do site, esticado, e o botão na barra é o do Edge. Se o WebView2 não existir ou não carregar, `janela.py` usa o Edge ou o Chrome desse jeito mesmo.

As telas nunca esperam programas de fora: `/api/sistema` responde com o que já se sabe, e `?conferir=true`, chamado depois que a tela apareceu, abre `claude`, `codex` e `agy` (uma vez por versão) e procura o LLM local.
