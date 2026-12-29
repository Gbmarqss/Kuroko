# Prova para o cliente

Antes de entregar, o cliente vê o capítulo pronto, comenta em cima da página e aprova. Ele não instala nada e não precisa de conta. Fica em **Exportar → Prova para o cliente**.

<img src="img/interface/prova.png" width="300" alt="A prova no celular do cliente, com um comentário sendo escrito">

## Arquivo ou link?

| | Arquivo | Link |
|---|---|---|
| O que você manda | um `.html` | um endereço |
| Seu computador precisa ficar ligado | não | sim, com o Kuroko aberto |
| Como a resposta volta | o cliente manda uma mensagem e você cola em **Colar resposta…** | sozinha |
| Bom para | prazo de dias | resolver na hora |

No iPhone, a prévia de arquivos pode não rodar a parte dos comentários: o cliente precisa abrir o `.html` num navegador. Se for difícil, use o link.

## O que acontece com a resposta

- Cada comentário vira um **apontamento de QC** no ponto que o cliente tocou, com a marca **cliente**. Suas notas internas de QC não aparecem para ele.
- Numa segunda prova, ele vê o que já tinha pedido e o que você marcou como corrigido.
- Se uma página mudar depois da aprovação, a tela Exportar avisa quantas mudaram.
- Colar a mesma resposta duas vezes não repete os comentários.

## O link e a segurança

- Quem tiver o link vê as páginas **daquele capítulo** e pode mandar uma resposta. Mais nada: um servidor separado cuida só da prova, e o do Kuroko continua fechado para fora.
- O endereço tem um código secreto e deixa de valer quando você clica em **Encerrar** ou fecha o Kuroko.
- O caminho até a internet é o [cloudflared](https://github.com/cloudflare/cloudflared), da Cloudflare (licença Apache 2.0). O Kuroko baixa o programa uma vez, só se você confirmar, e compara com o SHA-256 da versão oficial. As páginas passam pela rede da Cloudflare.
- É o serviço [Quick Tunnels](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/), sem conta. A Cloudflare o indica para testes e **não garante** que fique sempre no ar. Para prazo longo, mande o arquivo.
- O link funciona no Windows e no Linux de 64 bits (x86). No Mac, por enquanto, só o arquivo.
