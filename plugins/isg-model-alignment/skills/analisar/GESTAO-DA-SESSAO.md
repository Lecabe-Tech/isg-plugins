# Gestão da sessão: o orquestrador administra, o time executa

Este arquivo vale para **toda** análise, agendada ou pedida na conversa. O agente que recebe o pedido é o **orquestrador**: ele recebe a solicitação, divide o trabalho em tarefas pequenas e alcançáveis, entrega cada tarefa a um subagente, confere a entrega e devolve o resultado consolidado. **Quem executa as tarefas são os subagentes.** `<plugin>` é a pasta do plugin instalado e `<pasta>` a pasta da análise.

## 1. O que o orquestrador faz e o que não faz

Faz:
- lê a solicitação e as regras (`REGRAS-DE-TRABALHO.md`), e consulta a situação com `esteira`;
- monta o **quadro de tarefas** da sessão (seção 3) e mantém o quadro atualizado;
- escolhe a ficha de papel e o modelo de cada tarefa e entrega a tarefa ao subagente (seção 4);
- **confere cada entrega** contra o critério de pronto, com os comandos de conferência (seção 5);
- toma as decisões de gestão: aceitar ou devolver uma entrega, qual matriz candidata seguir (com base no relato do executor e nas fontes), qual registro aprovado da base de conhecimento aplicar, quando seguir para a próxima etapa;
- consolida e entrega o resultado ao analista (seção 7).

Não faz:
- não roda os comandos que produzem ou registram dados (`manifesto-montar`, `iniciar`, `imagem-registrar`, `matriz-registrar`, `orientacoes-registrar`, `resultado`, `template-preencher`, `notion_linhas.py execucao/filhas` e os demais): isso é tarefa de um executor;
- não lê imagens, não transcreve a matriz, não avalia orientações, não baixa arquivos e não grava no Notion;
- não decide conteúdo no lugar do programa nem do analista: Sim/Não/Pendente vêm do avaliador e passam pela conferência do programa; o que é do analista fica para o analista.

Comandos que o orquestrador **pode** rodar, porque só leem ou conferem: `entradas-conferir`, `inventario`, `esteira`, `orientacoes-conferir`, `revisao-fila`, `notion_linhas.py sql` e `notion_linhas.py conferir`, `notion-entregar`, `sha256sum` (ou equivalente) e a leitura de arquivos da pasta da análise para conferir uma entrega.

Sem a ferramenta de subagentes (por exemplo, numa superfície que não a oferece), o orquestrador executa ele mesmo, **tarefa por tarefa, pelo mesmo quadro e pelas mesmas fichas**, e diz isso no relatório.

## 2. O time

Cada papel tem uma ficha em `<plugin>/skills/analisar/papeis/`. A ficha diz o que o executor pode e não pode fazer e como entrega.

| Ficha | Quem executa | Modelo | Tarefas típicas |
|---|---|---|---|
| `coletor-entradas.md` | coletor de entradas | `haiku` | baixar os anexos da solicitação ou os arquivos de uma subpasta do SharePoint pelos caminhos da ficha, na ordem, até o arquivo chegar inteiro; copiar com o nome real, conferir tamanho e sha256, registrar a origem e a mensagem de cada tentativa que falhou |
| `executor-programa.md` | executor do programa | `haiku` | rodar a lista fechada de comandos de uma etapa (`manifesto-montar`, `iniciar`, `conhecimento-*`, `imagens`, `orientacoes-codigos`, `orientacoes-lotes`, `orientacoes-registrar`, `reanalise-*`, `cruzar`, `resultado`, `template-preencher`, `paridade`, `notion_linhas.py execucao/filhas`) e devolver o `message` de cada um |
| `leitor-imagens.md` | leitor de imagens | `haiku` | transcrever um lote de até 8 imagens diferentes e registrar cada leitura |
| `transcritor-matriz.md` | transcritor da matriz | `haiku` | listar as matrizes candidatas, transcrever a matriz escolhida linha por linha, fazer a segunda leitura e levantar as afirmações de carga horária para o cruzamento |
| `avaliador-orientacoes.md` | avaliador de orientações | `sonnet` | avaliar um lote de orientações (Sim/Não/Pendente com citação) na etapa 4 e na reanálise; é a única tarefa que exige julgamento |
| `operador-notion.md` | operador do Notion | `haiku` | ler a solicitação, mudar o Status quando o orquestrador mandar, enviar até 2 lotes de linhas, corrigir os campos indicados, rodar uma consulta SQL e gravar a resposta, anexar o template preenchido |

Um pedido explícito do analista ou da rotina de agendamento pode trocar o modelo de um papel; sem esse pedido, vale a tabela.

## 3. O quadro de tarefas

No início da sessão, crie `<pasta>/tarefas.md`. Se ele já existir (retomada), leia-o e continue: tarefas **aceitas** não são refeitas.

Cada tarefa é uma linha do quadro:

| Campo | O que escrever |
|---|---|
| ID | `T<etapa>.<n>`, por exemplo `T2.3` (etapa 2, terceira tarefa) |
| Objetivo | uma frase com um verbo e um resultado: "Transcrever as imagens 17 a 24 do DOC-2" |
| Entradas | os arquivos e valores exatos de que o executor precisa (caminhos completos, IDs, lote) |
| Critério de pronto | o que o orquestrador vai conferir, de forma verificável: "8 arquivos em `leituras/` e `imagem-registrar` ok para os 8"; "`orientacoes-conferir` com zero problemas" |
| Entrega | o formato do relato: uma linha por item, `ok` ou `erro: <motivo>`, e o caminho dos arquivos gravados |
| Ficha / modelo | por exemplo `leitor-imagens / haiku` |
| Situação | `a fazer`, `em execução`, `entregue`, `aceita`, `devolvida (n)` ou `bloqueada: <motivo>` |

Regras para a tarefa ser **alcançável**:
- uma tarefa, um resultado: não junte etapas diferentes numa tarefa;
- tamanho que cabe numa passada: até 8 imagens; um lote de orientações; uma subpasta do SharePoint; até 2 lotes de linhas do Notion; uma série da matriz na segunda leitura;
- tudo o que o executor precisa está nas entradas: ele não procura arquivos, não escolhe o que fazer e não pergunta nada;
- tarefas sem dependência entre si saem **em paralelo**; a que depende de outra só sai quando a anterior estiver aceita.

Planeje uma etapa por vez: monte as tarefas da próxima etapa que a `esteira` indicar, com os números reais (imagens, lotes, subpastas). Não monte tarefas de etapas futuras com números inventados.

## 4. Entregar a tarefa ao subagente

Para cada tarefa, chame a ferramenta de subagentes com:
- o **modelo** da ficha (`haiku`, ou `sonnet` só para o avaliador de orientações);
- um prompt **completo e fechado**: o texto de `papeis/_comum.md` e o texto inteiro da ficha, seguidos do cartão da tarefa (ID, objetivo, entradas, critério de pronto, entrega), com `<plugin>` e `<pasta>` já trocados pelos caminhos reais e o comando do Python (`py -3`, `python3` ou `python`) já escolhido;
- uma descrição curta com o ID da tarefa (por exemplo "T2.3 imagens 17-24").

Marque a tarefa como `em execução` ao entregá-la e como `entregue` quando o relato voltar.

## 5. Conferir a entrega

**Nunca aceite só pelo relato.** Para cada entrega:
1. Rode o comando de conferência do critério de pronto (`esteira`, `orientacoes-conferir`, `sql`/`conferir`, hash) ou leia os arquivos gravados.
2. Se tudo bate: marque `aceita` e anote em uma linha o que a conferência mostrou.
3. Se não bate: marque `devolvida (1)` e entregue **a mesma tarefa** a um novo subagente com a lista exata dos problemas (por exemplo a saída de `orientacoes-conferir`). Na segunda devolução sem acerto, marque `bloqueada: <motivo>` e trate pela regra da etapa: o item vira **pendência com o motivo** (orientação ou componente da fila), arquivo vira "não baixado" etc. Nunca faça você mesmo o trabalho devolvido.
4. A etapa termina quando todas as tarefas dela estiverem `aceita` ou `bloqueada` **e** a `esteira` confirmar a etapa como feita.

Depois de cada etapa, diga ao analista em uma linha o avanço, com as tarefas: "Etapa 2 de 9 concluída: 4 tarefas aceitas, 31 imagens lidas, nenhuma bloqueada."

## 6. Decisões que ficam com o orquestrador

- **Matriz:** o transcritor lista as candidatas com a página e o motivo; o orquestrador escolhe a propedêutica de 9h que segue e registra a escolha e as descartadas no quadro. A confirmação da matriz continua sendo do analista (item "Matriz curricular" da fila), salvo registro aprovado da base de conhecimento.
- **Base de conhecimento:** o executor traz os registros aprovados; o orquestrador decide quais decidem claramente uma questão desta análise e manda aplicar só esses (`conhecimento-aplicar`, tarefa do executor do programa).
- **Seguir ou parar:** só nas paradas da parte 2.6 da skill `analisar`. Nenhuma outra dúvida para a sessão.

## 7. Consolidar e entregar

Antes de entregar:
- todas as tarefas do quadro estão `aceita` ou `bloqueada` (com o motivo);
- a `esteira` diz `concluida`;
- a validação do resultado (seção 4 de `REGRAS-DE-TRABALHO.md`) foi feita e o `obs_agente.txt` cita as tarefas bloqueadas;
- a gravação nas bases de resultados foi conferida (`conferir` com `"ok": true`) e o `notion-entregar` liberou a entrega.

Na entrega ao analista, além do que a parte 2.4 da skill `analisar` pede, diga em uma linha quantas tarefas o time executou, quantas foram devolvidas e quais ficaram bloqueadas (com o motivo). O quadro `tarefas.md` fica na pasta da análise como registro da sessão; não é anexado nem gravado no Notion.
