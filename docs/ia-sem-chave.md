# IA sem chave de API: usando a conta que você já tem

Nem todo mundo tem (ou quer pagar) uma chave de API. O Kuroko aceita estes caminhos, todos oficiais:

| Provedor (`--provider`) | Como entra | Custo | Observação |
|---|---|---|---|
| `codex` | **ChatGPT**: Codex CLI oficial, `codex login` com a conta do ChatGPT | usa o limite do seu plano | a OpenAI permite usar o plano do ChatGPT pelo Codex |
| `antigravity` | **Gemini**: Antigravity CLI oficial (`agy login` com a conta Google) | cota do seu plano Google | a CLI não recebe imagem no modo sem janela ([abaixo](#gemini-pela-conta-google-antigravity-cli)) |
| `manual` + MCP | **Claude**: você abre o Claude Code e ele traduz os blocos do Kuroko | uso normal da sua assinatura | o jeito permitido de usar o Pro/Max ([abaixo](#claude-code-conduzindo-o-kuroko-recomendado-para-claude)) |
| `claude-code` | **Claude**: o Kuroko chama o Claude Code oficial já logado | o limite normal do plano | experimental ([abaixo](#claude-code-chamado-pelo-kuroko-experimental)) |
| `openrouter` | login pelo navegador (OAuth oficial), sem copiar chave | créditos da sua conta OpenRouter | `python -m kuroko login openrouter` ou o botão na interface |
| `gemini` | chave grátis do Google AI Studio | grátis com limite diário | aistudio.google.com/apikey |
| `local` | Ollama, LM Studio, llama.cpp | zero | [LLM local](llm-local.md) |
| `anthropic` | chave do Console ou `ant auth login` | por token | o padrão da linha de comando |

**O Kuroko nunca lê, copia nem guarda o login do Claude ou do ChatGPT.** Quem guarda esses tokens é o
programa oficial de cada empresa; o Kuroko só chama o programa. Chaves (OpenRouter, Gemini, Anthropic)
ficam no cofre do sistema (Windows Credential Manager, Keychain do macOS, Secret Service no Linux) ou,
sem cofre, num arquivo só seu (`~/.config/kuroko/credenciais.json`, permissão 0600). Nada disso vai para
o repositório, o CBZ ou os relatórios.

## ChatGPT (Codex CLI)

```bash
npm install -g @openai/codex
codex login                       # abre o navegador, entre com a conta do ChatGPT
python -m kuroko.batch paginas/cap01 --series "Obra" --provider codex
```

Cada pedido roda `codex exec` numa pasta temporária vazia, em modo só leitura, com o schema JSON da
resposta. Recortes de texto duvidoso vão como imagem (`--image`). `MANGA_CODEX_MODEL` troca o modelo.

## Gemini pela conta Google (Antigravity CLI)

```bash
# Windows (PowerShell): irm https://antigravity.google/cli/install.ps1 | iex
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy login                         # entre com a conta Google
python -m kuroko.batch paginas/cap01 --series "Obra" --provider antigravity
```

Cada pedido roda `agy -p` sem janela, numa pasta temporária vazia, com `--sandbox`, com o schema JSON da
resposta e com toda ação exigindo aprovação (no modo sem janela, a CLI recusa sozinha o que precisaria de
aprovação). Nesse modo a CLI só aceita texto: os recortes de OCR duvidoso vão como a 2ª leitura do OCR.
`MANGA_AGY_MODEL` troca o modelo (lista em `agy models`).

**Pode usar o login do Antigravity?** Só pelo programa oficial. Os termos do Antigravity permitem chamar
a CLI de outro programa e rodar sem janela, mas proíbem usar as credenciais (tokens OAuth) dela fora do
programa oficial. No começo de 2026 o Google suspendeu contas de quem fazia isso por ferramentas como o
OpenClaw. O Kuroko só chama o `agy`; nunca lê o token.

## Claude Code conduzindo o Kuroko (recomendado para Claude)

A Anthropic não permite que programas de terceiros usem o login do claude.ai. O que é permitido é
**você** usar o Claude Code, e o Claude Code usar as ferramentas do Kuroko (MCP):

```bash
claude mcp add kuroko -- python -m kuroko.mcp            # uma vez (opcional: --biblioteca CAMINHO)
python -m kuroko.batch paginas/cap01 --series "Obra" --provider manual
```

O `manual` lê e prepara tudo; os textos ficam em `work/pendente_*.json`. Aí, no Claude Code:

> traduza os blocos pendentes do Kuroko e redesenhe o capítulo

Ferramentas que o Claude Code recebe:

| Ferramenta | O que faz |
|---|---|
| `kuroko_pendentes` | lista os blocos esperando tradução, com o prompt e o schema |
| `kuroko_responder` | grava a resposta de um bloco (confere os campos obrigatórios) |
| `kuroko_redesenhar` | refaz o capítulo: limpeza, diagramação, CBZ e PDF de prova |

## Claude Code chamado pelo Kuroko (experimental)

```bash
npm install -g @anthropic-ai/claude-code
claude                            # entre com /login uma vez
python -m kuroko.batch paginas/cap01 --series "Obra" --provider claude-code
```

O Kuroko roda `claude -p` sem nenhuma ferramenta (`--tools ""`), sem servidores MCP, sem salvar sessão,
numa pasta temporária vazia, com o schema JSON da resposta.

O uso sai do limite normal do plano, o mesmo da conversa. A Anthropic chegou a anunciar uma cobrança separada, mas
[pausou a mudança](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) (texto de outubro de 2026). Pode mudar.

**Por que experimental:** a Anthropic [permite](https://code.claude.com/docs/en/legal-and-compliance) que você entre com a sua conta no Claude Code
oficial, mas não que outros programas passem pedidos pelo plano em nome dos usuários. O Kuroko só chama o programa que você instalou; o caminho
sem dúvida é o [Claude Code conduzindo o Kuroko](#claude-code-conduzindo-o-kuroko-recomendado-para-claude).

**Chave de API no computador:** o Claude Code usa uma `ANTHROPIC_API_KEY` no lugar do seu login quando a encontra. O Kuroko a esconde dele; quem quer
usar a chave escolhe "Claude API (chave)".

`MANGA_CLAUDE_CODE_BUDGET=2` limita o gasto por pedido em dólares. Modelos: `MANGA_CLAUDE_CODE_MODEL`
(padrão `sonnet`) e `MANGA_CLAUDE_CODE_MODEL_ESC` (padrão `opus`, só para trechos difíceis com imagem).

## OpenRouter: navegador ou chave

```bash
python -m kuroko login openrouter
```

Abre a página do OpenRouter; você entra (Google, GitHub ou e-mail) e autoriza. O OpenRouter devolve
uma chave só sua, que o Kuroko guarda no cofre. Na interface é o botão **Entrar pelo navegador**.
Se você já tem uma chave, use **Colar chave**.

## NVIDIA, OpenAI, Groq e outros, por chave

Em **Ajustes > Quem traduz > Adicionar por chave de API**: escolha o serviço, cole a chave e escolha o modelo da lista. Já vêm prontos NVIDIA, OpenAI,
Groq, DeepSeek, Mistral, Cerebras e Together. **Outro serviço** aceita o endereço de qualquer API compatível com a da OpenAI.

- O Kuroko pede a resposta no formato mais seguro (schema JSON) e, se o serviço recusar, tenta os mais simples.
- Vai só texto. O balão que o OCR não leu bem segue com a segunda leitura, sem imagem.
- Modelos pequenos erram mais nomes e formato: use o **Testar** e um capítulo curto antes de um lote.
- Preço e limite são os do serviço. Na troca automática de IA, eles só entram se você marcar.

## Gemini

Crie uma chave grátis em aistudio.google.com/apikey e cole na interface (ou `export GEMINI_API_KEY=...`).
Usa a API compatível com OpenAI do Google. Modelos: `MANGA_GEMINI_MODEL` (padrão `gemini-2.5-flash`) e
`MANGA_GEMINI_MODEL_ESC` (padrão `gemini-2.5-pro`).

## Por que não existe "entrar com a conta do Claude/ChatGPT" direto no Kuroko

- **Anthropic**: proíbe que apps de terceiros ofereçam login do claude.ai ou passem pedidos pelas
  credenciais do Pro/Max. O "Sign in with Claude" serve só para identificar a pessoa.
- **Google**: proíbe usar o token do Gemini CLI ou do Antigravity fora do programa oficial; por isso o
  Kuroko chama o `agy` (permitido) ou usa a chave do AI Studio.
- **OpenAI**: o caminho suportado hoje é o Codex CLI.

Copiar o token de outro programa funcionaria por um tempo, mas viola os termos e pode bloquear a sua conta.

## Limite do plano e modelo

Em **Ajustes > Quem traduz**, cada IA pronta mostra o modelo e quanto do limite já foi. O Kuroko pergunta ao programa oficial e não lê o seu login:

| IA | De onde vem o limite | De onde vem a lista de modelos |
|---|---|---|
| Claude Code | `/usage` do próprio programa | apelidos oficiais (`haiku`, `sonnet`, `opus`, `fable`) |
| Codex | `codex app-server`, `account/rateLimits/read` | `model/list` |
| Antigravity | `agy usage` (CLI 1.5.22 ou mais nova) | `agy models` |
| OpenRouter | limite e gasto da chave, pela API | API |
| Gemini e Anthropic (chave) | não informam por aqui: veja no site de cada um | API |

O número é guardado por alguns minutos e conferido de novo depois das chamadas de uma tradução, no máximo uma vez a cada 45 segundos. O modelo escolhido vale também para os trechos
difíceis. As variáveis `MANGA_*_MODEL` valem mais do que a escolha da tela.

### Quando o limite acaba

A tradução para no primeiro pedido recusado por falta de cota. Nada do que já foi feito se perde. Na página da obra você escolhe:

- **Esperar:** continua sozinho quando o limite volta. Se a IA não disser a hora, tenta a cada 30 minutos. O Kuroko precisa estar aberto; se você fechar, ele volta a esperar na próxima vez que abrir.
- **Trocar de IA:** continua com outra que esteja pronta no computador.
- **Parar:** dá para continuar depois pelo botão "Continuar".

Em **Ajustes > Quem traduz > Quando o limite da IA acabar** essa escolha pode ficar pronta. Na troca automática, o Kuroko manda uma fala curta para conferir se a outra IA responde. OpenRouter, a API do Claude e os serviços por chave podem cobrar por uso e só entram se você marcar. O modo MCP nunca entra, porque depende de você.
