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
| **Início** | obras, escolha da IA (login ou chave) e o que esta máquina tem (GPU ou CPU) |
| **Obra** | capítulos com etapa (novo, IA pendente, em revisão, pronto, aprovado), envio de páginas (imagens, `.cbz`, `.zip`, arrastando), fila de tradução com progresso e cancelar, glossário da obra |
| **Editor** | a página no centro, a lista de textos à esquerda e um único painel à direita que muda com o modo |
| **Exportar** | checagens antes de publicar, CBZ, PDF de prova, PNGs em `.zip`, fatias para plataformas de webtoon, abrir a pasta |

## Modos do editor

Um modo por função da equipe. O painel da direita mostra só o que aquela pessoa precisa.

| Modo | Quem usa | O que tem |
|---|---|---|
| **Tradução** | tradutor | original (dá para corrigir o OCR), tradução, versão curta, "manter o original", falas anterior e seguinte, termos do glossário que aparecem no texto, nota da IA, nota interna |
| **Revisão** | revisor | original × tradução, diferença entre o texto da IA e o editado, **por que conferir** (confiança baixa, não coube, inglês que sobrou...), revisado/aprovado, comentários, histórico do texto |
| **Letreiramento** | letrista | fonte (automática ou escolhida), se coube no balão, versão usada na página, avisos de QA da página, redesenhar |
| **QC** | controle de qualidade | clique na página para marcar um problema no lugar exato, com categoria e gravidade; estados aberto → corrigido → verificado; aprovar a página |

Tudo é salvo sozinho em `capitulos/capNNN/work/revisao.json` (com histórico de quem mudou o quê).
As edições entram na página quando você clica em **Redesenhar**: só aquela página é refeita, usando o
OCR e as respostas da IA que já estão guardados, sem gastar IA de novo. O texto editado à mão vale mais
que o da IA e não é trocado pelo dicionário de SFX.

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
| Redesenhar a página | `R` |
| Paleta de comandos | `Ctrl+K` |
| Atalhos | `?` |

Tema claro e escuro no botão ☀/☾ do canto (segue o sistema na primeira vez).

## API local

A interface usa uma API REST em `/api/...` (obras, capítulos, tarefas, edições, QC, exportação).
O código está em `kuroko/app.py`; a página em `kuroko/web/` (HTML, CSS e JS sem etapa de build).
