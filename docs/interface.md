# Interface (editor no navegador)

```bash
pip install -r requirements.txt
python -m kuroko serve                 # abre http://localhost:8765
python -m kuroko serve --biblioteca D:/Mangas/Kuroko --porta 9000
```

O servidor roda **só no seu computador** (escuta em 127.0.0.1 e recusa pedidos de outros sites).
A biblioteca é a mesma pasta do `kuroko.batch` (padrão `~/Kuroko`): dá para usar a interface e a linha
de comando na mesma obra.

![Editor](img/interface/editor-escuro.png)

## Telas

| Tela | Para quê |
|---|---|
| **Início** | a estante com as obras; **Importar** traz arquivos ou pastas ([como](#importar)) |
| **Ajustes** | a IA que traduz (as outras ficam em "Conectar outra"), atualização e, com placa de vídeo, a escolha entre placa e processador com teste de velocidade |
| **Obra** | capítulos com a situação e o próximo passo de cada um (Traduzir, Revisar, Exportar), adicionar capítulos, aprovar vários de uma vez, fila de tradução com progresso e cancelar, estilo da tradução e glossário da obra ([memória](#o-que-o-kuroko-aprende-com-você)), previsão de gasto |
| **Editor** | a página no centro, a lista de textos à esquerda e um único painel à direita que muda com o modo |
| **Exportar** | arquivos sempre em dia com o editor, o que falta conferir, CBZ, PDF de prova, PNGs em `.zip`, fatias para plataformas de webtoon, PSD em camadas, roteiro em Word ou planilha ([detalhes](#continuar-em-outro-programa)), abrir a pasta |

## Importar

Escolha arquivos, escolha uma pasta ou arraste para qualquer lugar da janela (Início ou Obra). Servem `.cbz`, `.zip` e
pastas de imagens, vários capítulos e várias obras de uma vez. O nome diz o resto:

| Nome | Vira |
|---|---|
| `Minha Obra - Cap. 027.cbz` | Minha Obra, capítulo 27 |
| `minha-obra-chapter-26-1.zip` | Minha Obra, capítulo 26.1 |
| `Minha Obra/Capítulo 3/001.png` | Minha Obra, capítulo 3 |

![Conferir e importar: a lista com a obra e o número de cada capítulo](img/interface/importar.png)

Antes de copiar, aparece a lista para conferir. Nome e número podem ser corrigidos ali, capítulo que já existe vem desmarcado
e, sem número no nome, o Kuroko sugere o próximo livre. **Importar e traduzir** já põe tudo na fila; **Só importar** deixa para depois.
Ao escolher uma pasta, o Windows pode pedir confirmação; ao arrastar, não pede. `.cbr`, `.rar` e PDF ainda não são lidos.

## Da tradução ao arquivo

1. **Traduzir.**
2. **Revisar**: a fila mostra só o que tem motivo para conferir. Quando estiver bom, **Aprovar tudo** aprova o capítulo inteiro.
3. **Exportar**: CBZ e PDF já estão com as suas correções. Não há o que gerar de novo.

Aprovar é opcional e nunca impede de exportar. Serve para você ou a equipe saber o que já foi visto: editar uma página tira a
aprovação só dela, e só o texto que mudou volta para a fila. Quem trabalha em equipe ainda pode aprovar página por página, no modo QC.

### Pasta de exportação

Em **Ajustes > Exportar**, escolha a pasta que recebe os capítulos prontos: outro disco, pasta sincronizada ou pasta da rede (`\\servidor\obras`).
Cada obra ganha a sua subpasta. O que vai também se escolhe ali: CBZ, PDF ou PNG. Para uma obra ir a outro lugar, use o menu "..." dela > **Pasta de exportação**.

Na tela da obra, marque os capítulos e use **Exportar selecionados**, ou **Exportar aprovados**. O arquivo só aparece na pasta quando está inteiro. Se a rede cair, o capítulo fica
marcado com o motivo e os outros continuam. Os arquivos também ficam na biblioteca.

### Preferências

**Ajustes > Editor e tela** guarda o tamanho da interface, o modo em que o capítulo abre, a vista da Revisão (por exemplo, sempre lado a lado), a vista dos outros modos e se o
contorno das caixas aparece. "A última vista usada" lembra a de cada modo.

### Balão sem tradução

Na Revisão, apague a tradução e escolha o que fica no balão: **Sem texto** (o original é apagado) ou **Com o original**. Depois é só aprovar.

## Modos do editor

Um modo por função da equipe. O painel da direita mostra só o que aquela pessoa precisa.

| Modo | Quem usa | O que tem |
|---|---|---|
| **Tradução** | tradutor | original (dá para corrigir o OCR), tradução, versão curta, manter ou só apagar o original, pedir a tradução de um texto só à IA, falas anterior e seguinte, termos do glossário que aparecem no texto (com aviso quando a tradução não usa o termo), nota da IA, nota interna |
| **Revisão** | revisor | **fila do capítulo inteiro**: só os textos com motivo para conferir, com o motivo escrito; tradução editável ali mesmo; aprovar já leva ao próximo; comentários e histórico ([como a fila escolhe](revisao.md#fila-de-revisão)) |
| **Letreiramento** | letrista | mover, redimensionar e girar o texto direto na página; fonte, tamanho, cor, contorno e maiúsculas; pincel de limpeza; se coube no balão e os avisos da página |
| **QC** | controle de qualidade | clique na página para marcar um problema no lugar exato, com categoria e gravidade; estados aberto → corrigido → verificado; aprovar a página ou todas |

## Editar na própria página

O que aparece no centro **é a página final**. Cada edição é salva na hora e a página se redesenha em menos
de um segundo, sem gastar IA. Funciona igual em páginas de mangá e na tira contínua do webtoon.

![Letreiramento: o texto escolhido com as alças de tamanho e giro](img/interface/letreiramento.png)

| Para | Como |
|---|---|
| Mover o texto | modo Letreiramento: arraste, ou use as setas (`Shift` anda 10 px) |
| Mudar o tamanho da área ou girar | alças em volta do texto; a letra se ajusta à área |
| Voltar atrás em tudo o que mexeu num texto | **Voltar ao automático** no painel |
| Criar uma caixa | ferramenta **Nova caixa** e arraste; o texto embaixo é lido sozinho |
| Juntar caixas | marque com `Shift` + clique e **Juntar** |
| Dividir ou apagar uma caixa | botões ao lado da caixa escolhida; apagar deixa o original na página |
| Limpar uma sobra | **Pincel**: apagar (usa o fundo em volta), pintar com uma cor (`Alt` + clique pega a cor da página) ou restaurar o desenho original |
| Desfazer | `Ctrl+Z`, quantas vezes precisar, mesmo depois de fechar o programa |

O capítulo todo rola de forma contínua, e só as páginas perto da tela são carregadas. O zoom com `Ctrl` + roda do mouse segue
o cursor, e o botão do meio arrasta a página.

### Páginas e obras

Nas miniaturas, arraste para mudar a ordem; o menu **⋯** de cada uma acrescenta, troca a imagem ou apaga. Traduções e
edições acompanham a página. Ao trocar a imagem por outra versão da mesma página (de maior resolução, por exemplo), dá para
manter os textos no lugar. O menu **⋯** ao lado do nome da obra muda o nome ou apaga a obra inteira.

Enquanto uma tradução roda no capítulo, dá para continuar editando os textos. Mudar as páginas espera ela terminar.

### Onde fica gravado

As edições ficam em `capitulos/capNNN/work/revisao.json`, separadas do que foi lido e do que a IA respondeu, com o
histórico de quem mudou o quê. O texto editado à mão vale mais que o da IA e não é trocado pelo dicionário de SFX. CBZ e PDF
se atualizam ao sair do editor ou abrir Exportar: só as páginas que mudaram são redesenhadas, sem IA.

## Atalhos

Os atalhos ficam nas dicas dos botões e na janela **?**, não escritos nos botões.

| Ação | Tecla |
|---|---|
| Confirmar e ir ao próximo texto | `Ctrl+Enter` |
| Começar a editar a tradução | `Enter` |
| Abrir a auditoria, em qualquer tela | `Ctrl+Shift+S` |
| Próximo / anterior texto | `J` / `K` |
| Próxima / anterior página | `]` / `[` |
| Modos Tradução, Revisão, Letreiramento, QC | `1` `2` `3` `4` |
| Ver o original enquanto segura | `Espaço` |
| Original, tradução, lado a lado | `O`, `T`, `L` |
| Prévia no celular (só em [webtoon](webtoon.md)) | `C` |
| Só o que precisa de atenção | `A` |
| Mostrar/ocultar as caixas | `B` |
| Selecionar, nova caixa, pincel | `V`, `N`, `P` |
| Juntar, dividir, apagar caixas | `M`, `D`, `Delete` |
| Desfazer, refazer | `Ctrl+Z`, `Ctrl+Shift+Z` |
| Tamanho do pincel | `[` `]` |
| Página inteira, tamanho real | `Ctrl+0`, `Ctrl+1` |
| Redesenhar a página | `R` |
| Paleta de comandos | `Ctrl+K` |
| Atalhos | `?` |

Tema claro e escuro no botão ☀/☾ do canto (segue o sistema na primeira vez).

## Auditoria

`Ctrl+Shift+S` abre e fecha o painel em qualquer tela (também em Ajustes > Esta máquina). Ele só mede enquanto está aberto.

| Coluna | O que mostra |
|---|---|
| Computador | processador, memória, espaço livre no disco da biblioteca, tamanho da biblioteca e dos modelos |
| Kuroko | processador e memória de cada parte: interface, tradução, editor, programa da IA e janela |
| IA hoje | pedidos, falhas, tokens, imagens, tempo de espera, custo e limite do plano |
| Erros e avisos | os últimos, com o detalhe ao clicar |

Na pasta de configuração (`%APPDATA%\kuroko` no Windows, `~/.config/kuroko` nos outros) ficam:

- `registros/erros.log`: falhas da interface, das tarefas e da IA. Cada arquivo tem até 500 KB e ficam três antigos. Chaves, e-mails e o caminho da sua pasta pessoal são retirados antes de gravar. O nome da obra aparece.
- `uso-ia.jsonl`: uma linha por pedido à IA, com modelo, tokens, tempo e custo. O texto do mangá não é guardado ali.

Nada disso sai do computador.

## O que o Kuroko aprende com você

- **Estilo da tradução**, na tela da Obra: você ou tu, honoríficos (-san, -kun, -nim) e um recado livre para a IA. Vale para o
  que for traduzido daqui para a frente.
- **Suas correções**: as últimas traduções que você mudou no editor vão como exemplo nos próximos capítulos. O botão **Ver**
  mostra exatamente o que a IA recebe.
- **Termos**: se você trocar a tradução de um termo do glossário num balão, o editor oferece **Usar sempre**. A tela mostra
  onde a forma antiga ainda está, você desmarca o que não quiser, e cada página vira um passo do desfazer. A troca não mexe em
  artigo nem em concordância ("a guilda" → "a grêmio"): confira antes de aplicar.
- **Guardar um termo**: o **+** ao lado de Glossário, no painel de tradução. O que estiver selecionado já vem preenchido.

Antes de traduzir, a tela da Obra diz quantas páginas ainda precisam da IA. Com chave da Anthropic ou do OpenRouter, mostra
também o valor aproximado em dólar; depois, a fila mostra quanto custou. Assinatura gasta o limite do plano, sem valor por capítulo.

## Continuar em outro programa

Na tela Exportar, depois que o capítulo foi gerado:

- **Páginas em PSD**: um `.zip` com as páginas em camadas para o Photoshop ou o [Photopea](https://www.photopea.com).
  Cada fala é uma camada de texto editável, e a limpeza e o original ficam separados. Instale antes as fontes da pasta
  `fontes` do `.zip`. O que for mudado no PSD não volta para o Kuroko.
- **Roteiro**: original e tradução numa tabela, em Word (`.docx`) ou planilha (`.csv`), para quem revisa fora do Kuroko.
  Mude só a coluna Tradução e use **Trazer de volta**: a tela mostra o que muda antes de aplicar, e cada página vira um
  passo do desfazer. No Word, texto riscado pelo controle de alterações conta como apagado.
- **Glossário em planilha**: no menu do glossário, na tela da Obra. Ao trazer, os termos novos entram, os que já existem
  são atualizados e nada é apagado. Confira e salve.

## API local

A interface usa uma API REST em `/api/...` (obras, capítulos, tarefas, edições, QC, exportação).
O código está em `kuroko/app.py`; a página em `kuroko/web/` (HTML, CSS e JS sem etapa de build): `app.js` tem as telas, `importar.js` a importação, `editor.js` o editor, `palco.js` as páginas e tudo o que se arrasta
sobre elas, `comum.js` as peças que todos usam.

## De que a interface é feita

HTML, CSS e JavaScript sem framework nem etapa de compilação: as telas abrem na hora e nada é buscado na internet.

- **Ícones:** [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons), da Microsoft (MIT), a família do Windows. `scripts/icones.py` gera `icones.js` só com os usados.
- **Letra:** [Inter](https://rsms.me/inter/) (SIL OFL), embutida.
- **Controles:** `controles.js` cuida das dicas, do seletor de cor e do número que muda ao arrastar o nome do campo. As listas usam o `select` estilizável do WebView2; num navegador sem esse recurso, abre a lista comum.

As licenças estão em `kuroko/web/LICENCAS.md`.
