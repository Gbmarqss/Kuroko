# Revisão dos pendentes

O Kuroko foi feito para **não travar** quando a IA falha, e para mostrar ao revisor exatamente onde olhar.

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
  "items": [
    {"page": "004", "id": 1, "ocr_fixed": "W-WAIT... I FORGOT MY TICKET!", "action": "translate",
     "translation": "P-PERAÍ... ESQUECI MEU BILHETE!", "short": "P-PERAÍ! ESQUECI O BILHETE!",
     "confidence": 0.95, "needs_image": false, "note": "revisão manual"}
  ],
  "glossary": [{"term": "Kenji", "pt": "Kenji"}],
  "chapter_summary": "Resumo curto do trecho."
}
```

- `id` é o número depois do `#` no prompt (`[004#1]`).
- `short` é a versão curta, usada quando a completa não cabe no balão.
- `action: "keep"` deixa o texto como está (logo, crédito, texto em japonês).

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
