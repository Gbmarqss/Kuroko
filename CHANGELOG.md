# Mudanças

## 1.4.0

- **Leitura muito mais certa:** o Kuroko perdia linhas curtas dos balões ("DO YOU MIND", "LET'S", o "I" sozinho), e a IA traduzia a frase quebrada.
  Agora ele lê linha por linha e não perde nenhuma. Também parou de ler palavra curta de cabeça para baixo ("NOW!" virava "IMON").
- **Frase deitada na lateral da página** é lida, traduzida e escrita no mesmo sentido.
- Para aproveitar num capítulo já traduzido: menu do capítulo > **Ler as páginas de novo e traduzir** (usa a IA).

- **Mais IAs por chave de API:** em Ajustes > Quem traduz, **Adicionar por chave de API** aceita NVIDIA, OpenAI, Groq, DeepSeek, Mistral, Cerebras, Together e qualquer serviço compatível com a API da OpenAI. Cole a chave, escolha o modelo e o Kuroko já testa.
- **OpenRouter** também aceita colar a chave, sem entrar pelo navegador.
- O aviso de "uso extra" do Claude saiu: o uso sai do limite normal do plano.

- **Fala que ficava em inglês sem motivo:** se a IA deixar de fora ou esquecer uma fala dentro de um balão, o Kuroko pede de novo só ela, uma vez.
- O leitor repetia uma letra quando partia a palavra em duas ("YES." virava "YES S.") e a IA podia descartar a fala. Corrigido.
- Fala curta que ficou em inglês ("YES.", "BYE!") agora aparece na Revisão; antes só as de 3 palavras ou mais apareciam. Texto
  solto fora do balão que ficou em inglês também.
- "OBRIGADA", "ESTOU PERDIDA" e parecidos viram aviso para conferir quem fala, e a IA recebe a regra de não chutar o feminino.
- Aviso para aspas que abrem e não fecham. "TINGLE" vira "ARREPIO", e não "FORMIGA".
- Letra inclinada lida como símbolo ("HOLD ON!" virava "△TOH ON!") agora é percebida, e o Kuroko lê de novo de outro jeito.
- **Aprovar tudo** diz quantos balões ainda estão no idioma original.

- **Letra do tamanho da original:** o Kuroko mede a letra no próprio desenho. Antes ele estimava pela caixa do leitor, e muita fala saía miúda com espaço sobrando no balão.
- **Balão estreito:** o texto chega um pouco mais perto da borda antes de diminuir, as reticências ficam juntas quando a fonte permite, e fala longa usa linhas mais cheias em vez de uma coluna comprida.
- **CBZ do tamanho certo:** página que chega em JPEG ou WebP sai em JPEG de qualidade alta. Antes tudo saía em PNG, e o arquivo ficava 3 a 4 vezes maior.
  Página que chega em PNG continua em PNG, sem perda. A exportação em PNG não muda. Capítulo antigo, que não guardava o formato, sai em JPEG.
- **Capítulos já traduzidos:** menu "..." do capítulo > **Redesenhar sem IA** aplica a letra nova e mantém as suas correções.

- **Claude e ChatGPT pelo plano:** uma chave de API guardada no Kuroko ou no Windows tomava o lugar do seu login no programa oficial. Com a chave sem crédito, aparecia "O limite de uso acabou" mesmo com o plano livre. Agora o programa oficial sempre usa o seu login.
- **Testar** mostra a resposta original da IA e diz qual cota acabou: a do plano, a da conta de API ou a de uso extra.
- Se o Claude Code estiver sem login ou entrando por chave de API, Ajustes avisa e diz como corrigir.

## 1.3.0

### O texto cabe melhor no balão

- **Balão de lembrança com pontinhos, listras ou granulado:** o Kuroko agora enxerga o balão inteiro. Antes ele marcava "não coube" até em "TÁ..." e deixava um remendo cinza atrás da letra. Agora a textura continua por baixo do texto novo.
- **Motor de encaixe refeito:** tamanho da letra, número de linhas e ponto de quebra são escolhidos juntos. O texto segue a forma do balão, evita letra miúda, palavrinha sozinha na linha e sílaba separada à toa, e não parte "SUMIYAMA-SAN" no meio do nome.
- A limpeza não apaga mais a retícula do cenário em volta do balão.
- **Capítulos já traduzidos:** no menu "..." do capítulo, **Redesenhar sem IA** aplica o encaixe novo e mantém a tradução e as suas correções.

### Muito menos IA

- **Imagem só do balão que não deu para ler.** "...", "!", "?!" e placas em japonês num capítulo em inglês se resolvem no seu computador. Palavra estranha vai só como texto. Nunca vai a página inteira.
- **Resposta enxuta:** a IA devolve a tradução e o que mudou, sem repetir o original. Nos capítulos de teste, a resposta ficou cerca de 70% menor.
- A IA recebe o tamanho do balão quando ele é apertado, para a tradução já nascer cabendo.
- Palavra que sobrou no idioma original é corrigida só com texto, sem imagem e sem o modelo mais caro.
- **Ajustes > Quem traduz > Mostrar imagem à IA:** escolha "Nunca" para não mandar nenhuma.

### Limite do plano e modelo à vista

- **Quanto do limite já foi:** Claude Code, Codex e Antigravity mostram a sessão e a semana, com a hora em que voltam. O número aparece em Ajustes e na tela da obra, e é conferido de novo enquanto a tradução anda. Consultar não gasta a cota de tradução.
- Com 90% ou mais usado, o Kuroko avisa antes de começar a traduzir.
- **Escolha do modelo** de cada IA em Ajustes > Quem traduz. "Automático" continua sendo o padrão.

### Quando o limite da IA acaba

- **O Kuroko para na hora,** sem insistir nos pedidos seguintes, e guarda o que já foi lido e traduzido. O aviso aparece em qualquer tela, com a hora em que o limite volta.
- **Você escolhe:** esperar (ele continua sozinho na hora certa), trocar para outra IA pronta no computador, ou parar. Ao continuar, só vai para a IA o que falta.
- **Troca automática:** em Ajustes > Quem traduz > Quando o limite da IA acabar. Antes de trocar, ele confere se a outra IA responde. As que cobram por uso só entram se você marcar.

### Auditoria e registro de erros

- **Ctrl+Shift+S** em qualquer tela abre o painel: processador, memória e disco, quanto cada parte do Kuroko gasta, pedidos e tokens da IA hoje e na semana, limite do plano e últimos erros.
- **Registro de erros** gravado no seu computador, sem chaves nem e-mails. Dá para abrir a pasta ou copiar um relatório pronto para pedir ajuda.

### Preferências

- **Ajustes > Editor e tela:** tamanho da interface (90% a 150%), em que modo o capítulo abre e a vista de cada modo. Dá para deixar a Revisão sempre lado a lado.

### Exportar para a sua pasta

- **Pasta de exportação** em Ajustes, para todas as obras, ou no menu "..." da obra, só para ela. Pode ser pasta da rede.
- **Exportar vários capítulos de uma vez:** marque os capítulos, ou use "Exportar aprovados". A exportação segue enquanto você usa o resto do programa.

### Corrigido

- **Balão sem tradução pode ser aprovado.** Ao apagar a tradução, você escolhe se ele fica sem texto ou com o original.
- **Letra lida como número:** "I'LL GO!" lido como "100 111" dava um aviso sobre um número que não existe na página, e a fala podia sumir. Agora o texto é lido outra vez e o aviso diz o que conferir.
- O botão "Testar" da IA dizia que não veio tradução mesmo quando ela vinha.

## 1.2.0

A 1.1.0 e a 1.1.1 não chegaram a ser publicadas; tudo delas está aqui.

**Quem tem a 1.0.0 precisa baixar e instalar esta à mão uma vez.** As próximas chegam pelo botão, dentro do programa. Suas obras e configurações continuam no lugar.

### Do arquivo ao capítulo pronto, com menos passos

- **Importar vários capítulos de uma vez:** escolha os arquivos, escolha uma pasta ou arraste tudo para a janela. O Kuroko acha a obra e o número de cada capítulo pelo nome, mostra a lista para conferir e avisa o que já existe. "Importar e traduzir" faz o resto.
- **Aprovar tudo:** um botão aprova o capítulo inteiro depois da revisão. Também dá para aprovar vários capítulos de uma vez, na tela da obra. Aprovar é opcional: nunca impede de exportar.
- **Os arquivos se atualizam sozinhos.** O botão "Gerar de novo" não existe mais: o que você corrige já está no CBZ e no PDF quando abre Exportar, sem IA e sem esperar a tradução dos outros capítulos.
- Cada capítulo mostra o próximo passo: Traduzir, Revisar ou Exportar.

### Corrigido

- **Corrigir à mão não leva mais o capítulo de volta à IA.** Só as páginas que mudaram são redesenhadas. Ao traduzir, página já lida não é lida outra vez e texto que você já escreveu não é pedido.
- **Balão vazio:** texto que não cabe de jeito nenhum agora aparece, marcado como "não coube".
- **A tela antiga continuava aparecendo depois de atualizar.** A janela guardava a interface da versão anterior.
- **Tradução que falhou parecia pronta.** Se a IA não responde, a tarefa agora termina em erro, com o motivo. Se faltou só uma parte, aparece um aviso e um botão para pedir o que faltou.
- **O Kuroko não traduzia em alguns Windows** e mostrava `INVALID_ARGUMENT` ao abrir o `detector.onnx`. Ele não depende mais dos atalhos que o Windows recusava, e um modelo estragado é baixado de novo sozinho.
- A janela podia voltar em branco depois de minimizada.
- O programa podia falhar ao abrir se lesse as configurações enquanto elas eram gravadas.
- As mensagens de erro apareciam cortadas.
- Num `.cbz` com pastas dentro, as páginas podiam entrar fora de ordem.

### Novo

- **Quebra de linha no balão:** o Enter que você escreve na tradução vale. Sem ele, o Kuroko escolhe quebras equilibradas, sem deixar "O", "DE" ou "QUE" pendurado no fim da linha, e só separa sílabas quando a letra ficaria pequena demais.
- **Andamento de verdade:** etapa atual, página em que está, porcentagem e tempo que falta. Uma indicação no topo acompanha a tradução em qualquer tela.
- **Testar a IA** em Ajustes: manda uma fala curta e mostra a resposta ou o erro.
- **Atualização automática:** um aviso no topo quando sai versão nova. Um clique baixa, outro reinicia já atualizado. O arquivo é conferido antes de instalar, e nada acontece no meio de uma tradução. Dá para desligar.
- **Interface refeita:** ícones do Windows (Fluent) e controles próprios no lugar dos do navegador.
- **Início** virou uma estante com capas, e as opções de IA e da máquina foram para **Ajustes**.
- Cada fonte aparece com a própria letra na lista do letreiramento.
- A barra da janela acompanha o tema claro ou escuro.

### Por dentro

- Suporte a chave de licença, desligado nesta versão: todas as funções estão liberadas.
- `CONTRIBUTING.md` com as regras para quem quiser mandar código.

## 1.0.0

Primeira versão: tradução de mangá, manhwa e webtoon, editor na página, memória da obra, fila de revisão, prova para o cliente, exportação em CBZ, PDF, PSD e roteiro, e instalador para Windows.
