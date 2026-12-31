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
| **Início** | a estante com as obras |
| **Ajustes** | a IA que traduz (as outras ficam em "Conectar outra"), atualização e, com placa de vídeo, a escolha entre placa e processador com teste de velocidade |
| **Obra** | capítulos com etapa (novo, IA pendente, em revisão, pronto, aprovado), envio de páginas (imagens, `.cbz`, `.zip`, arrastando), fila de tradução com progresso e cancelar, estilo da tradução e glossário da obra ([memória](#o-que-o-kuroko-aprende-com-você)), previsão de gasto |
| **Editor** | a página no centro, a lista de textos à esquerda e um único painel à direita que muda com o modo |
| **Exportar** | checagens antes de publicar, CBZ, PDF de prova, PNGs em `.zip`, fatias para plataformas de webtoon, PSD em camadas, roteiro em Word ou planilha ([detalhes](#continuar-em-outro-programa)), abrir a pasta |

## Modos do editor

Um modo por função da equipe. O painel da direita mostra só o que aquela pessoa precisa.

| Modo | Quem usa | O que tem |
|---|---|---|
| **Tradução** | tradutor | original (dá para corrigir o OCR), tradução, versão curta, manter ou só apagar o original, pedir a tradução de um texto só à IA, falas anterior e seguinte, termos do glossário que aparecem no texto (com aviso quando a tradução não usa o termo), nota da IA, nota interna |
| **Revisão** | revisor | **fila do capítulo inteiro**: só os textos com motivo para conferir, com o motivo escrito; tradução editável ali mesmo; aprovar já leva ao próximo; comentários e histórico ([como a fila escolhe](revisao.md#fila-de-revisão)) |
| **Letreiramento** | letrista | mover, redimensionar e girar o texto direto na página; fonte, tamanho, cor, contorno e maiúsculas; pincel de limpeza; se coube no balão e os avisos da página |
| **QC** | controle de qualidade | clique na página para marcar um problema no lugar exato, com categoria e gravidade; estados aberto → corrigido → verificado; aprovar a página |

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
histórico de quem mudou o quê. O texto editado à mão vale mais que o da IA e não é trocado pelo dicionário de SFX. CBZ, PDF
e fatias são refeitos na tela Exportar, que avisa quando estão desatualizados.

## Atalhos

Os atalhos ficam nas dicas dos botões e na janela **?**, não escritos nos botões.

| Ação | Tecla |
|---|---|
| Confirmar e ir ao próximo texto | `Ctrl+Enter` |
| Começar a editar a tradução | `Enter` |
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
O código está em `kuroko/app.py`; a página em `kuroko/web/` (HTML, CSS e JS sem etapa de build): `app.js` tem as telas, `editor.js` o editor, `palco.js` as páginas e tudo o que se arrasta
sobre elas, `comum.js` as peças que todos usam.

## De que a interface é feita

HTML, CSS e JavaScript sem framework nem etapa de compilação: as telas abrem na hora e nada é buscado na internet.

- **Ícones:** [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons), da Microsoft (MIT), a família do Windows. `scripts/icones.py` gera `icones.js` só com os usados.
- **Letra:** [Inter](https://rsms.me/inter/) (SIL OFL), embutida.
- **Controles:** `controles.js` cuida das dicas, do seletor de cor e do número que muda ao arrastar o nome do campo. As listas usam o `select` estilizável do WebView2; num navegador sem esse recurso, abre a lista comum.

As licenças estão em `kuroko/web/LICENCAS.md`.
