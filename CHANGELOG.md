# Mudanças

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
