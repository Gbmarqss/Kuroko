# SFX (onomatopeias): por que não traduzir ao pé da letra

Traduzir SFX pelo significado fica impreciso e estranho. "SLAM" vira "BATIDA" e "WHOOSH" nem tem tradução.
Nas edições em inglês aparecem dois tipos de SFX, e cada um pede um tratamento:

| Tipo | Exemplo EN | O que é | Tratamento no Kuroko | Exemplo PT-BR |
|---|---|---|---|---|
| **Som** | WHOOSH, BONK, SLAM, THUD, CLICK | imita um som | adapta o **som** ao padrão do mangá BR. Muitos ficam iguais | VUUSH, POF, BAM, TUM, CLIC · CRASH, BANG, SPLASH |
| **Descritivo** | CLASP, STARE, LOOM, JOLT | descreve a ação (é como as edições em inglês "legendam" SFX japonês sem equivalente) | verbo ou substantivo curto que combine com a **cena** | AGARRA, ENCARA, SURGE, SOLAVANCO/ESTREMECE |

## Como é aplicado

1. **Prompt da IA:** a regra acima vai junto com cada pedido.
2. **Dicionário (`kuroko/sfx_br.py`):** ~140 SFX comuns (90 de som, 48 descritivos), aplicado depois da IA e sem custo:
   - **som:** o dicionário vale sobre a IA. Assim o mesmo SFX sai igual em todos os capítulos ("CLATTER" sempre "CLAC");
   - **descritivo:** vale a escolha da IA, que vê o contexto ("JOLT" do trem é "SOLAVANCO", de uma pessoa é "ESTREMECE"). O dicionário só entra quando a IA falha (deixou em inglês ou escreveu uma frase);
   - num balão de fala, palavra descritiva é tratada como fala ("LOOK!" fica com a IA);
   - mantém alongamentos ("WHOOOOSH" vira "VUUUUSH"), repetições ("BONK BONK BONK" vira "POF POF POF") e a pontuação da IA ("BAM!").
3. **SFX japonês** (かな/漢字 desenhado) nunca é apagado. Só a legenda em inglês é trocada.

## Modos (`MANGA_SFX_MODO`)

| Modo | Som | Descritivo | Quando usar |
|---|---|---|---|
| `adaptar` (padrão) | equivalente BR | verbo curto | leitura mais natural em PT-BR |
| `som` | equivalente BR | fica em inglês | quem prefere não "explicar" a cena |
| `manter` | fica em inglês | fica em inglês | estilo de algumas editoras: SFX intocado |

## Personalizar

Edite os dicionários `SOM` e `DESCRITIVO` em `kuroko/sfx_br.py`. A chave é o SFX em inglês, sem pontuação e em maiúsculas.
Quantos SFX passaram pelo dicionário, pela IA ou foram mantidos aparece no [resumo de cada capítulo](metricas.md).
