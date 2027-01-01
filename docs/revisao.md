# Revisão dos pendentes

O Kuroko foi feito para **não travar** quando a IA falha, e para mostrar ao revisor exatamente onde olhar.

## Fila de revisão

No editor, o modo **Revisão** abre na fila: os textos do capítulo que têm algum motivo para conferir, em ordem de leitura. Corrija a tradução ali mesmo, aprove (`Ctrl+Enter`) e o próximo aparece. **Pular** deixa o texto para o fim. A aba **Página** mostra todos os textos da página.

Os motivos vêm de regras em `kuroko/duvidas.py`, sem gastar IA:

| Motivo | Quando aparece |
|---|---|
| sem tradução, ficou no original, não coube | não dá para entregar assim (vermelho) |
| glossário | o original tem o termo e a tradução usa outro nome |
| número, pergunta, negação | está no original e sumiu na tradução (negação só do inglês) |
| curta ou longa demais | o tamanho não combina com o original |
| mesma fala de outro jeito | o original se repete no capítulo com traduções diferentes |
| leitura incerta, IA em dúvida | o OCR ou a IA não teve certeza |
| letra pequena | bem menor que o original e que o resto do capítulo |

Aprovar guarda os motivos que você viu. Se depois surgir um **novo** (o texto mudou e não coube, por exemplo), ele volta para a fila. Texto sem tradução não sai da fila só por ser aprovado.

**Aprovar tudo**, no pé da fila, aceita o capítulo inteiro de uma vez, com as mesmas regras.

**O que a fila não pega:** uma frase fluente, do tamanho certo e com o sentido errado. Fila vazia não substitui ler o capítulo uma vez antes de entregar.

## 1. O PDF de prova

`<Obra> - Cap. NNN [PT-BR] - prova.pdf` mostra cada página como **original | tradução**:

- **Vermelho**: o texto precisa de revisão. O motivo aparece escrito: confiança baixa, inglês que sobrou, "não coube" etc.
- **Laranja, "SFX? não lido"**: o detector viu texto ali, mas o OCR não conseguiu ler. Confira no olho.
- **Topo da página**: avisos de QA, como texto que ultrapassa o balão ou letra pequena demais.

## 2. Blocos pendentes

Quando a API não responde (timeout, erro 429/503, JSON inválido), o bloco vira:

```
capitulos/cap029/work/pendente_004-007.json
```

com três campos:

- `prompt`: o texto exato que iria para a IA (OCR de cada balão, bíblia da obra, contexto);
- `arquivo_resposta`: o nome do arquivo que você deve criar, por exemplo `llm_bloco_004-007.json`;
- `schema`: o formato esperado.

Os textos desse bloco ficam **no original** até alguém responder.

### Como responder

Crie o `arquivo_resposta` na mesma pasta `work/`:

```json
{
  "items": [{"ref": "004#1", "t": "P-PERAÍ... ESQUECI MEU BILHETE!"}],
  "fora": ["004#2"],
  "sfx": [],
  "ocr": [{"ref": "004#1", "t": "W-WAIT... I FORGOT MY TICKET!"}],
  "curtas": [{"ref": "004#1", "t": "P-PERAÍ! ESQUECI O BILHETE!"}],
  "duvidas": [],
  "glossary": [{"term": "Kenji", "pt": "Kenji"}],
  "chapter_summary": "Resumo curto do trecho."
}
```

- `ref` é o código entre colchetes no prompt (`[004#1]`).
- `fora` lista o que fica como está (logo, crédito, texto em japonês).
- `ocr`, `curtas`, `sfx` e `duvidas` são opcionais: só as exceções. `curtas` é usada quando a tradução completa não cabe.

O formato da 1.2, com todos os campos em cada texto, continua aceito.

Depois rode de novo com `--skip-extract`. Só o que estava faltando é processado, e o capítulo é refeito em segundos.

Quem responde pode ser você, outra IA (cole o `prompt` no ChatGPT/Claude e peça o JSON) ou outro modelo do OpenRouter mais tarde.

## 3. Regras de qualidade da tradução

As mesmas regras valem para a IA e para quem revisa:

- Gagueira se traduz junto: "B-BUT" vira "M-MAS", e "W-WAIT" vira "P-PERAÍ".
- Onomatopeia se adapta ao padrão BR, sem tradução ao pé da letra: "WHOOSH" vira "VUUSH", "BONK" vira "POF", "SLAM" vira "BAM" ([SFX](sfx.md)).
- Concordância de gênero e número conforme a bíblia, por exemplo personagem feminina recebe "ELA" e "CANSADA".
- Acentos sempre, e caixa alta se o original estiver em caixa alta.
- Nomes próprios e honoríficos como estão na bíblia.

Itens que quebram essas regras são marcados pela checagem automática (`lint`). Eles vão para uma 2ª consulta à IA com o recorte da cena e, se continuarem ruins, aparecem em vermelho no PDF.
