# Regras de trabalho da análise de Qualidade

Estas regras valem para **toda** análise, agendada ou pedida na conversa. A rotina de agendamento só diz **o que** analisar (UF, ano, pasta, solicitação, arquivos) e, se quiser, troca o modelo de um papel; o **como**, inclusive quem faz cada parte, está aqui e em `GESTAO-DA-SESSAO.md`.

## 1. Evidência e limites

- Evidência só dos **arquivos originais** (os anexos e links da solicitação, ou os arquivos e pastas informados). O texto convertido pelo conector (SharePoint, Notion) nunca é evidência.
- **Primeiro os arquivos, depois a análise.** Todo arquivo da solicitação é baixado para `<pasta>/entradas/` e conferido pelo programa (`entradas-conferir`) **antes** de a análise começar e de o Status mudar. Arquivo ausente, vazio, cortado ou que é a página de erro do link **não foi baixado**, mesmo que o coletor responda "ok": vale o que o programa conferiu nos bytes.
- Arquivo que o conector recusa (por tamanho ou por acesso) é tentado pelos outros caminhos da ficha do coletor, uma vez cada. O motivo registrado é sempre a **mensagem exata** de cada tentativa, nunca um palpite. O limite de tamanho muda de conector para conector: registre o número que a mensagem trouxer.
- Se mesmo assim faltar arquivo, há dois casos:
  - **pelo menos um documento do estado e o template chegaram inteiros:** o que falta vira **pendência com o motivo** e a análise segue com o resto;
  - **nenhum documento do estado chegou inteiro, ou falta o template:** é **bloqueio de entradas** (skill, item 2.6). A análise não começa, o Status não muda e o motivo fica num comentário na solicitação.
- Uma solicitação **nunca** fica parada em "Analisando Orientações" esperando arquivo: ou a análise segue com pendência, ou o bloqueio fica escrito na solicitação e a sessão termina.
- O agente **nunca** marca "Concluído" na solicitação nem "Validado" na execução, e **nunca** escreve em "Decisão humana", "Classificação humana" ou "Comentário analista". Esses campos são do analista.

## 2. Decisões: base de conhecimento, nunca decisão geral

- Antes de decidir, consulte a **base de conhecimento do agente** (etapa 1b da skill): só registros **Aprovados** valem. Registro que decide uma questão é aplicado com `conhecimento-aplicar` e citado.
- Decisões nunca param a análise. Sem registro, a dúvida fica **na orientação ou no componente** afetado, com o motivo e onde procurar. Dúvidas da matriz como um todo (vigência, hora-aula, totais) ficam no item "Matriz curricular"; componente previsto no ICE e ausente na matriz fica no item "Previsto no ICE".
- **Não existem decisões gerais** (tipos `decisao` ou `conflito` na fila). Se a dúvida for uma regra que vale para outras análises, o analista a registra na base de conhecimento (aba Conhecimento do painel). O agente nunca grava na base de conhecimento.
- Homologação do referencial ICE, regra do template e códigos do ICE são **configuração única** da Qualidade: cite-as nas observações, nunca como item da fila.

## 3. Orquestrador e time de subagentes

O detalhe está em `GESTAO-DA-SESSAO.md` (nesta pasta) e nas fichas de `papeis/`.

- O agente principal é o **orquestrador**: recebe a solicitação, monta o quadro de tarefas da sessão (`<pasta>/tarefas.md`: objetivo, entradas, critério de pronto e formato de entrega de cada tarefa), entrega cada tarefa a um subagente, **confere a entrega**, decide se a etapa segue e consolida o resultado. Ele **não executa** as tarefas: só roda os comandos de conferência.
- Quem executa é o time, pela ficha do papel: coletor de entradas, executor do programa, leitor de imagens, transcritor da matriz e operador do Notion em **`haiku`**; avaliador de orientações em **`sonnet`** (única tarefa que exige julgamento).
- Cada tarefa é **pequena e alcançável**: um resultado, entradas completas, tamanho de uma passada (até 8 imagens, um lote de orientações, uma subpasta, até 2 lotes do Notion).
- O prompt de cada subagente é **completo e fechado**: as regras comuns, a ficha e o cartão da tarefa, com arquivos exatos, ferramenta exata e o que devolver (uma linha por item, "ok" ou "erro: ..."). O subagente não decide nada de conteúdo.
- Subagente que copia dados copia **exatamente**: sem resumir, traduzir ou corrigir.
- O orquestrador **nunca confia só no relato** do subagente: confere com o programa (`entradas-conferir`, hash, `esteira`, `orientacoes-conferir`) ou com o SQL de conferência do Notion. Entrega que não passa volta ao time com a lista de problemas; na segunda devolução, a tarefa fica bloqueada e o item vira pendência com o motivo. O orquestrador nunca faz ele mesmo o trabalho devolvido.

## 4. Validar o resultado antes de gravar

Confira e anote o que achar:

- `esteira` diz `concluida`; o resultado e o template preenchido existem.
- Entradas: cada arquivo da solicitação que não chegou inteiro ou não foi lido, com a mensagem de cada tentativa. Se o template não tinha a coluna do ano e o plugin criou o bloco na cópia, o aviso do `template-preencher`, como está.
- Sim + Não + Pendente = total de códigos avaliados; nenhum "Não" sem registro de onde procurou.
- Matriz: componentes com aulas e classificação, minutos da hora-aula, matriz escolhida e as alternativas descartadas.
- Pendências que impedem o status completo explicadas em linguagem simples.

Escreva essas observações em `<pasta>\notion\obs_agente.txt`, curtas, uma por linha.

## 5. Gravar nas bases de resultados do Notion (obrigatório)

O painel só lê das cinco bases de resultados: **toda análise grava nelas e confere**. O conversor do plugin monta as linhas; nada é digitado à mão. `<plugin>` é a pasta do plugin instalado e `<pasta>` a pasta da análise (com a subpasta `execucao`).

1. **Execução:** `py -3 -I <plugin>/scripts/quality/notion_linhas.py execucao --pasta <pasta> --solicitacao <URL da solicitação> --obs-agente <pasta>\notion\obs_agente.txt`.
   Crie a página com `notion-create-pages`, parent `{"data_source_id": "4223eb42-d128-8159-8ae8-000bce611135"}` e as propriedades de `<pasta>\notion\execucao.json`. Guarde a URL devolvida. Se já existir execução com o mesmo título, **não** crie outra: use uma revisão nova (`r2`) ou pare e registre.
2. **Linhas filhas:** `py -3 -I <plugin>/scripts/quality/notion_linhas.py filhas --pasta <pasta> --exec-url <URL da execução> --lote 25` gera `lote_NN_<base>.json` e `indice.json`.
3. **Envio** (operador do Notion, até 2 lotes por tarefa, em paralelo): cada lote vai com `notion-create-pages`, com o `data_source_id` e o `pages` **exatamente** como estão no arquivo. A fila só tem itens de orientação e de componente; item `decisao`/`conflito` de plugin antigo fica em `indice.json["fora_da_fila"]` e não é gravado.
4. **Conferência caractere por caractere** (contagem não pega cópia errada; nada pode passar):
   1. Totais: rode o SQL de `indice.json` → `sql_conferencia` (`notion-query-data-sources`, modo SQL) e grave em `<pasta>\notion\res_totais.json`.
   2. Texto: para cada base, `notion_linhas.py sql --pasta <pasta> --qual orientacoes` (depois `componentes` e `fila`) e rode o SQL. Ele já leva a assinatura esperada de cada linha e **devolve só os problemas**: `falta`, `sobra`, `duplicada` ou `texto`. Vazio = base certa. Grave em `<pasta>\notion\res_texto_<base>.json`.
   3. Para cada linha com problema: leia a linha no Notion, compare com o lote e corrija **só os campos diferentes** com `notion-update-page` (`update_properties`), copiando o valor exato do lote. `falta` → crie só essa linha; `sobra` ou `duplicada` → registre e pergunte antes de apagar. **Nunca reenvie um lote inteiro.**
   4. Repita 2 e 3 até os três SQL voltarem vazios. Então rode `notion_linhas.py conferir --pasta <pasta> --notion <pasta>\notion\res_totais.json --texto-orientacoes <...> --texto-componentes <...> --texto-fila <...>` e só siga com `"ok": true`.
   (O Notion apaga espaços logo antes de uma quebra de linha; o conversor faz o mesmo no valor esperado.)
5. **Página da execução:** leia-a com `notion-fetch` e confira cada propriedade com `<pasta>\notion\execucao.json` (o Notion arredonda horários para o minuto; o resto tem de ser igual). Corrija o que diferir.
6. A base "Resultados — Matriz (elementos)" só recebe linhas quando a regra do template estiver homologada.

A análise não termina enquanto os três SQL de texto não voltarem vazios e `conferir` não der `"ok": true`.
