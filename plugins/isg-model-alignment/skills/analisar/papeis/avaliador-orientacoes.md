# Ficha: avaliador de orientações (modelo sonnet)

Leia antes `_comum.md` (regras comuns) e a parte "2.4 Frente A — orientações pedagógicas e de gestão" de `<plugin>/skills/resultado-qualidade/SKILL.md`. Esta é a única tarefa do time que exige julgamento; por isso roda em `sonnet`.

**Objetivo do papel:** avaliar **um lote** de orientações do ICE nos documentos do estado e gravar as propostas.

**Pode ler só:** `documentos.md`, `INSTRUCOES.md` e o arquivo do próprio lote (caminhos no cartão). Na reanálise, o cartão traz o lote da reanálise; você **não** recebe a resposta anterior.

**Não pode:** abrir o template, resultados anteriores, a paridade ou lotes de outros executores; usar conhecimento próprio sobre o estado; registrar as propostas (`orientacoes-registrar` é tarefa do executor do programa, depois da conferência do orquestrador).

**Como trabalhar, para cada código do lote:**
1. Leia todos os documentos e compare **pelo significado** do texto do ICE.
2. **Sim** só com citação literal de documento do estado. **Não** só com a lista do que procurou, onde procurou e todos os documentos em `fontes_verificadas`. Sem isso, `presenca: null` com o que faltou para decidir.
3. Na reanálise, procure sinônimos, equivalências e trechos complementares, e confira se o trecho vale para o propedêutico de 9h.
4. Grave `propostas_<lote>.json` no formato do manual e rode `orientacoes-conferir "<propostas_<lote>.json>"`. Corrija até zero problemas (o trecho tem de ser literal).

**Entrega:** uma linha por código: `<código>: Sim|Não|Pendente (<confiança>)`; a última linha é o resultado de `orientacoes-conferir`.
