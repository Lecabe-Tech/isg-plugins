# Changelog

Todas as mudanças relevantes deste plugin são registradas aqui.

## [0.1.11] - 2026-12-14

Lições da execução MG 2027 (QUA-18): o template preenchido não saiu porque o template do cluster não tinha a coluna de 2027, e a análise ficou três dias parada porque o documento principal não foi baixado.

### Alterado
- **Ano novo no template:** o template do cluster nunca traz a coluna de um ano que ainda não foi analisado. Quando a aba 1.1 ou 1.2 tem a UF mas não o ano, `template-preencher` resolve na cópia, que fica sempre com **dois anos da UF: o analisado e o anterior** (regra de 14/12/2026). O template original continua sem alteração e a entrega é válida.
  - **Dois anos ou mais na aba** (2025 e 2026, pedido de 2027): a cópia sai com 2026 e 2027. As respostas e observações de 2026 vão para as colunas de 2025, 2027 fica nas colunas de 2026 e os resultados de 2025 saem da cópia. Só cabeçalhos e valores mudam; nenhuma coluna é criada ou deslocada. Anos ainda mais antigos são esvaziados e ocultados. Registro: `blocos_reaproveitados`.
  - **Um ano só na aba:** o bloco do ano novo é criado (UF, ano e uma coluna de observações) depois da última coluna usada, com o estilo, a largura, a lista de validação e o formato condicional daquele ano. Nada do template é deslocado: fórmulas, mesclagens e as outras abas ficam como estão. Registro: `blocos_criados`.
- **Códigos de bloqueio separados:** `BLOCO_UF_ANO_AUSENTE` deixa de existir. Sem nenhuma coluna da UF na aba, o bloqueio é `BLOCO_UF_AUSENTE` (template de outro cluster); sem o ano, não há bloqueio. A skill proíbe relatar "o template não tem a UF" quando falta só o ano.
- O localizador de templates (`template_info`) aceita o template que tem a UF sem o ano e informa `coluna_do_ano_a_criar`; só recusa quando a UF não existe nas abas.
- **Primeiro os arquivos, depois a análise** (skill `analisar`, regras de trabalho, fichas do coletor de entradas e do operador do Notion, guia da rotina): a lista do que tem de chegar (`esperados.json`), os caminhos de download em ordem (conector, link temporário, SharePoint), a conferência pelo programa, uma segunda tentativa e só então a mudança do Status. O motivo registrado é a mensagem exata de cada tentativa.
- **Bloqueio de entradas:** sem nenhum documento do estado inteiro, ou sem o template, a análise não começa, o Status não muda e o agente deixa um comentário na solicitação com o arquivo, a mensagem de cada tentativa e como resolver. A rotina só volta a essa solicitação depois que a página for editada.
- Depois do `iniciar`, o orquestrador confere no `inventario` se os documentos do estado têm unidades lidas; sem nenhum documento lido, é bloqueio de entradas.
- Rotina: sem solicitação elegível, encerra em silêncio; solicitação que já tem execução gravada para a mesma revisão não é elegível.

### Adicionado
- Comando `entradas-conferir` (`scripts/quality/input_check.py`): confere os bytes de cada arquivo baixado (`ARQUIVO_AUSENTE`, `ARQUIVO_VAZIO`, `ARQUIVO_CORTADO`, `TAMANHO_DIFERENTE`, `HASH_DIFERENTE`, `NAO_E_O_DOCUMENTO` para a página de erro do link gravada com o nome do documento) e responde `ENTRADAS_CONFERIDAS`, `ENTRADAS_COM_PENDENCIA` ou `ENTRADAS_INSUFICIENTES`.

## [0.1.10] - 2026-12-08

### Alterado
- **O agente principal passa a ser o orquestrador da sessão** (pedido de 08/12/2026). Ele recebe a solicitação, monta o quadro de tarefas (`<pasta>/tarefas.md`, com objetivo, entradas, critério de pronto e formato de entrega de cada tarefa), entrega cada tarefa a um subagente, confere cada entrega com o programa e consolida o resultado. Ele não executa as tarefas: só roda os comandos de conferência (`esteira`, `orientacoes-conferir`, `revisao-fila`, `notion_linhas.py sql` e `conferir`, `notion-entregar`). Entrega que não passa volta ao time com a lista de problemas; na segunda devolução, a tarefa fica bloqueada e o item vira pendência com o motivo.
- **Quem executa é o time:** coletor de entradas, executor do programa, leitor de imagens, transcritor da matriz e operador do Notion em `haiku`; avaliador de orientações em `sonnet` (única tarefa que exige julgamento). A skill `analisar`, as regras de trabalho, o manual técnico (`resultado-qualidade`) e a skill `sip` (documento inteiro) dizem a ficha de cada tarefa.

### Adicionado
- `skills/analisar/GESTAO-DA-SESSAO.md`: o protocolo do orquestrador (quadro de tarefas, tarefa alcançável, entrega, conferência, devolução, consolidação).
- `skills/analisar/papeis/`: as fichas de papel do time (`_comum.md`, `coletor-entradas.md`, `executor-programa.md`, `leitor-imagens.md`, `transcritor-matriz.md`, `avaliador-orientacoes.md`, `operador-notion.md`). São instruções passadas no prompt de cada subagente; o plugin continua sem a pasta `agents/` (SPEC-001, REQ-SRF-03).

## [0.1.9] - 2026-12-08

### Quebra de compatibilidade
- **A fila de revisão não tem mais decisões gerais** (tipos `decisao` e `conflito`), por decisão de 07/12/2026. Todo item é de uma **orientação** ou de um **componente** da matriz. Um resultado gerado por versão anterior não passa mais na validação (a contagem da fila mudou): gere o resultado de novo (`resultado`).

### Alterado
- **Base de conhecimento do agente antes de decidir.** Nova etapa da esteira ("conhecimento"): `conhecimento-consulta` devolve a consulta só de leitura dos registros **Aprovados** da base "Base de conhecimento do agente" (Notion) para a UF e o ano; `conhecimento-registrar` guarda o resultado na execução (descarta Em revisão, Arquivado e outra UF/ano); `conhecimento-aplicar` registra que um registro decide uma questão, citando-o. Temas: `matriz_vigente`, `codigos_aplicaveis`, `valor_faixa` (só um dos extremos impressos na fonte) e `normativo_vs_oferta`. Sem conector, `conhecimento-registrar --indisponivel "<motivo>"`.
- **Sem registro, a dúvida fica no item afetado:** faixa no componente (com onde procurar), "o ICE prevê, a matriz não oferece" no componente (`ICE <nome>` quando ele não está na matriz), outros conflitos no componente, aplicabilidade de código em cada orientação (só quando ICE e template têm códigos e divergem), e vigência, hora-aula e totais no item único "Matriz curricular".
- **Configuração única, fora da fila:** `REFERENCIAL_NAO_HOMOLOGADO`, `REGRA_NAO_HOMOLOGADA`, `REGRA_DESCONHECIDA` e `CODIGOS_NAO_IDENTIFICADOS` aparecem em "Configuração da Qualidade" (resumo, observações e corpo da execução no Notion). `manifesto_ice.json` aceita `regras_homologadas` (impressão digital e data), copiadas para cada manifesto. Problemas de arquivos de entrada (`FONTE_AUSENTE`, `ACESSO_NEGADO`, `FORMATO_NAO_SUPORTADO`) também saem da fila e vão para as observações.
- Fila agrupada: grupos `G-MATRIZ` (antes `G-SELECAO` e `G-HORA_AULA`) e `G-COMPONENTE-…`; acabaram `G-HOMOLOGACAO-…`, `G-ENTRADA-…` e `G-CONFLITO-…`. Cada grupo traz `tipo`. A base "Fila de revisão" recusa gravar tipo diferente de `orientacao` ou `componente`.
- **Regras de trabalho no plugin** (`skills/analisar/REGRAS-DE-TRABALHO.md`): evidência só dos originais; arquivo ausente ou acima de 10 MiB vira pendência e a análise segue; campos do analista nunca gravados; base de conhecimento em vez de decisão geral; subagentes com prompt fechado e conferidos; validação do resultado (`obs_agente.txt`); gravação nas cinco bases de resultados com conferência caractere por caractere (corrigir só os campos diferentes, nunca reenviar um lote inteiro). A rotina de agendamento só diz o que analisar e quem faz cada parte.

### Adicionado
- `scripts/quality/notion_linhas.py` (antes fora do plugin): `execucao`, `filhas` (lotes para o conector), `sql` (conferência de totais e de texto) e `conferir`. Com `conferir` ok, as cinco bases ficam marcadas como conferidas para o `notion-entregar`. A referência de cada item da fila termina em `-ORIENTACAO-<código>`, `-COMPONENTE-<id>`, `-COMPONENTE-MATRIZ` ou `-COMPONENTE-ICE-<NOME>`, como o painel procura.

## [0.1.8] - 2026-11-25

### Quebra de compatibilidade
- `manifesto-montar` exige `--solicitacao` (o ID da solicitação no Notion); o padrão `UF-ANO-01` deixou de existir.
- O `resultado_qualidade.v1.json` e o `resumo.md` deixaram de ser entregas: a saída é o Notion. Quem lia esses arquivos deve ler as bases "Resultados — …".

### Alterado
- **O Notion é a única saída da análise.** O próprio plugin grava e confere as bases "Resultados — Execuções", "Orientações", "Matriz (componentes)", "Matriz (elementos)" e "Fila de revisão", e anexa o template preenchido na solicitação. O `resultado_qualidade.v1.json` e o `resumo.md` viram estado interno da execução: não são mais anexados nem linkados ("Resultado JSON" deixa de ser preenchido). O conteúdo do resumo vai para o corpo da página da execução.
- **Chave por execução** em todas as linhas: `<UF>-<ano>-<execução>-<item>` (ex.: `CE-2026-QUA13r1-AC1`). Duas execuções do mesmo estado e ano não colidem mais.
- **`manifesto-montar` exige `--solicitacao`** (o ID da solicitação no Notion). Acabou o padrão `UF-ANO-01`. Novas opções: `--revisao` e `--origem "<arquivo>=<link>"`.
- **Contagem da fila:** `revisao_humana.itens` passa a ser exatamente o número de itens da fila detalhada. Uma regra semântica confere isso. A seleção da matriz não conta mais duas vezes (`MATRIZ_NAO_CONFIRMADA` + "Seleção da matriz").
- A etapa 9 da esteira passa a ser a saída no Notion (bases + template).
- A gravação real nas bases e o upload na solicitação ainda não foram comprovados no Notion: os testes usam um Notion simulado. A primeira execução real serve de validação.
- A skill `analisar` lê o `page_id` do gatilho, baixa os anexos da solicitação pelo conector, avança o Status sem regredir, proíbe agendamentos e espera, e proíbe busca na web.

### Adicionado
- Comandos `notion-iniciar`, `notion-linhas`, `notion-planejar`, `notion-conferir`, `notion-entregar` e `notion-falha` (`scripts/quality/notion_results.py`):
  - criar, atualizar ou manter, nunca apagar;
  - releitura obrigatória;
  - campos do analista nunca gravados;
  - tarefa da fila já fora de "Aberta" não é tocada;
  - retomada sem duplicar;
  - Status "Aguardando Validação" só com tudo conferido.
- Anexos baixados da solicitação do Notion como origem aceita no manifesto (link da solicitação + `copia_local`).
- **Regras aprovadas do ICE** (`configuracao_ice`), vindas do `manifesto_ice.json` aprovado ou de `manifesto-montar --config-ice`:
  - `codigos`: um ICE em PDF deixa de gerar `CODIGOS_NAO_IDENTIFICADOS`;
  - `carga_minima`: novo conflito `CARGA_ABAIXO_MINIMO`;
  - `equivalencias_componentes`: nova base de classificação `equivalencia_aprovada`.
- A versão do plugin aparece na `esteira` e na linha da execução ("Motor").
- `docs/notion/ROTINA.md`: rotina na nuvem, webhook do Notion com o `page_id` e prompt-modelo.

## [0.1.7] - 2026-11-25

### Adicionado
- **Segunda passagem (reanálise)**, etapa 5 da esteira, limitada a uma rodada por versão das entradas e retomável (`reanalise-planejar`, `reanalise-registrar`, `reanalise-matriz`, `reanalise-documento`, `reanalise-concluir`, registro em `reanalise.json`):
  - só as orientações pendentes ou em revisão e os componentes da matriz em dúvida; os subagentes não veem a resposta anterior;
  - a decisão só é trocada por outra com evidência melhor; resposta contrária fica em revisão com as duas versões; decisão do analista nunca muda;
  - a segunda leitura da matriz é comparada célula a célula e nunca altera valores: duas leituras de imagem iguais continuam não verificadas;
  - documento que falta é pedido uma única vez, com todos os campos afetados.
- **Fila de revisão agrupada** (`revisao-fila --agrupada`): tarefas por causa, ação e fonte comum (matriz lida de imagem, cargas em faixa, hora-aula, decisões da Qualidade, classificações), com os itens detalhados originais. Conflitos e dúvidas individuais ficam separados. O `resumo.md` mostra a fila agrupada e o total de itens detalhados.
- **Publicação do template preenchido na solicitação do Notion** (`publicar-localizar`, `publicar-preparar`, `publicar-pagina`, `publicar-enviar`, `publicar-propriedades`, `publicar-confirmar`, `publicar-execucao`, `publicar-falha`):
  - identifica a solicitação pelo `page_id`; sem ele, só por ID de negócio com uma única correspondência. **Não há mais escolha da solicitação mais recente;**
  - confere UF, ano e ID antes de escrever, o hash do XLSX e se ele é do resultado atual;
  - mantém os anexos anteriores e só dá a publicação como feita depois de reler a página;
  - não regride o status e cria ou atualiza a linha da execução sem tocar na validação humana. Falha fica registrada e pode ser retomada.
- `revisao-fila --pasta <execução>`.

### Alterado
- **Confiança mínima técnica de 70%** no fluxo de Qualidade (`quality_policy.py`), em orientações, classificação da matriz e marcações do Excel. A EQV legada continua com 85%. Evidência só indireta, só de imagem ou página com aviso e "Não" com imagens pendentes ficam em revisão mesmo acima de 70%. Citação com relação "Distinto" não comprova presença.
- **Histórico do template fora da análise:** `referencias.json` não guarda mais respostas, observações, valores de matriz, hora-aula nem vigência do template, só quantos havia. `buscar` e `unidades` recusam o template. Documento declarado ao mesmo tempo como estadual e como template ou ICE não serve de prova de oferta.
- `template-preencher`:
  - o amarelo segue o estado de revisão do resultado;
  - hora-aula e vigência ausentes saem vazias e amarelas, sem herdar o ciclo anterior;
  - falta do bloco UF/ano ou do layout da matriz gera `ENTREGA_BLOQUEADA` (cópia só para conferência);
  - o registro `template_preenchido.json` guarda o hash do arquivo.
- Hora-aula ausente na proposta da matriz tem motivo claro, não mais "valor vazio sem motivo", e entra na fila como tarefa própria.

## [0.1.6] - 2026-11-19

### Corrigido
- **Template preenchido sem sobras do preenchimento anterior.** Quando o template chega já preenchido pelos analistas, nada desse preenchimento fica na cópia:
  - o bloco inteiro da UF e do ano é apagado antes de gravar, inclusive a segunda coluna de observações (no Cluster 2, a K de MG 2026);
  - a observação do plugin vai para a primeira coluna **visível** do bloco. A J, que ficou com a evidência do plugin na versão anterior, é oculta no template;
  - na aba de matriz, as notas digitadas ao lado da tabela também são apagadas.
- Aba de matriz: as fórmulas do template na coluna "Observações" voltam a ser mantidas. Elas mostram a nota geral e a lista de "Outros componentes" e tinham sido trocadas por observações de componente. As notas do plugin vão para a célula de observações gerais, abaixo de "Observações": fonte, classificações pela função educacional, faixas, linhas somadas e o que revisar.
- Os valores calculados antigos das fórmulas não aparecem mais em quem abre o arquivo sem recalcular.

### Alterado
- A cópia mostra só a UF analisada. As abas de matriz e as colunas das outras UFs ficam ocultas, não apagadas. `template-preencher --todas-ufs` mantém todas visíveis.
- `template-preencher` avisa quando o template já tinha respostas da UF e do ano. A `analisar` então roda a `paridade`, que compara linha a linha, como evidência, sem mudar o resultado.

## [0.1.5] - 2026-11-17

### Adicionado
- **Template preenchido** como etapa final da esteira `analisar` (comando `template-preencher`). O plugin grava uma cópia do template do cluster com o resultado:
  - abas 1.1 e 1.2 com Sim, Não ou Pendente em cada linha da UF e do ano, e a observação "Pág. X (documento): trecho";
  - aba de matriz da UF com as faixas como texto e as linhas de mesmo nome somadas;
  - em amarelo, o que precisa de decisão do analista.
  As outras abas, as colunas de outros estados e as fórmulas ficam como estão, e o Excel recalcula ao abrir. O template enviado não é alterado. A entrega da `analisar` passa a começar por esse arquivo.

### Corrigido
- Seleção da matriz: o texto que nomeia a oferta (por exemplo "jornada diária de 9h/a") vale como prova quando está fora da tabela, desde que no mesmo documento. Antes, uma matriz em imagem gerava o alerta falso "oferta de 9h não comprovada".
- Cruzamento: um componente com aulas lidas de imagem conta como oferecido. Antes, aparecia como conflito falso "exigido pelo ICE × sem aulas na matriz".

## [0.1.4] - 2026-11-17

### Adicionado
- **`/isg-model-alignment:analisar`**: a esteira completa da análise de Qualidade de um estado em um só pedido. O analista anexa os arquivos (ou informa a pasta ou o link do SharePoint) e pede "analisar <estado> <ano>"; o Claude prepara as entradas, lê as imagens, transcreve a matriz, avalia as orientações em lotes paralelos, cruza as frentes e entrega o resultado com a fila de revisão. Só para antes de começar se faltar entrada. Se for interrompida, continua de onde parou.
- Comando `esteira`: mostra as seis etapas da análise (feita, em andamento ou pendente) e o próximo passo.
- Comando `manifesto-montar`: monta o manifesto a partir dos arquivos enviados (documentos do estado, template e, se houver, ICE).

### Alterado
- `/isg-model-alignment:resultado-qualidade` volta a ser só por comando e passa a ser o manual técnico usado pela `analisar`.

## [0.1.3] - 2026-11-17

### Alterado
- Análise de Qualidade (`resultado-qualidade`): começa também quando o analista **pede a análise de um estado** em texto livre, sem digitar o comando, e segue um roteiro **até o resultado**. Ela só para antes de começar se faltar entrada (documento do estado, template da UF ou referencial ICE); faixas, classificações duvidosas, conflitos e homologações viram pendências na fila de revisão, sem interromper a análise.
- Referencial ICE em **local fixo**: deixe `referencial_ice` vazio no manifesto para usar o referencial configurado no plugin (pasta ou link do SharePoint, com `manifesto_ice.json` aprovado). O plugin nunca escolhe um referencial por conta própria; cópia de teste ou não aprovada é recusada. A homologação vem do `manifesto_ice.json` quando ele tem a data. Novo comando `ice-padrao`.
- Template de outro cluster: a análise para logo no início e diz quais UFs o template enviado cobre, em vez de ler tudo para depois falhar.

### Adicionado
- Matriz com **valores em faixa** (por exemplo "3 ou 4h/a"): a faixa é registrada como está, sem escolher um valor, e fica pendente com o pedido do documento oficial que a fonte cita. Os **totais impressos na fonte** são conferidos contra a soma dos componentes; um total que não fecha aponta linha faltando na transcrição.
- Imagens repetidas: a mesma figura em várias páginas é lida uma vez só, e a leitura é copiada para as repetidas.
- `unidades --pagina N`: lê pelas páginas do PDF, com as imagens delas.

## [0.1.2] - 2026-11-17

### Alterado
- Análise de Qualidade (`/isg-model-alignment:resultado-qualidade`) com **entradas fechadas**: roda só com os arquivos enviados, a pasta informada (a pasta entra com todos os arquivos dentro dela) ou o **link do SharePoint** informado. O link é lido da cópia que o OneDrive mantém no computador (biblioteca sincronizada ou atalho em "Meus arquivos") ou de uma cópia baixada pelo analista; o comando `sharepoint` mostra se a cópia existe. Outros endereços da internet são recusados e o plugin não pesquisa nem baixa documentos; se faltar um documento, a frente fica pendente e o plugin pede o arquivo.
- Tabelas de matriz em PDF: o programa remonta linhas e colunas pela posição do texto (também em páginas deitadas) e confere em que **série** está cada número. Série declarada que não bate com a tabela fica não verificada; tabela ilegível fica marcada para o analista. Novo comando `tabela-pdf` mostra a grade reconstruída. O resultado passa para a versão de conteúdo 1.1 (novo método de evidência `celula_layout_conferida`); resultados 1.0 continuam válidos.
- Imagens: os trechos em imagem saem exportados para a pasta da execução, ligados ao trecho, para a leitura de imagem ser feita na figura exata (comando `imagens`). Avisos internos da biblioteca de PDF não aparecem mais na tela.

### Adicionado
- **Fila de revisão** no resumo e no comando `revisao-fila`: as decisões do analista em ordem de importância, cada uma com o que decidir e onde está a evidência.
- Avaliação das orientações **em lotes**, que podem ser feitos em paralelo: `orientacoes-lotes` prepara o texto dos documentos, os lotes de orientações e as instruções, sem nada do preenchimento dos analistas; `orientacoes-conferir` confere um lote antes de registrar.

## [0.1.1] - 2026-11-16

### Adicionado
- Análise de Qualidade da entrega 1 (`/isg-model-alignment:resultado-qualidade`, SPEC-017), só para o Ensino Médio Integral propedêutico de 9h: a partir das quatro entradas (orientações estaduais, matriz estadual, template do cluster e referencial ICE), em PDF, Word, Excel, imagem, texto ou HTML, transcreve e classifica a matriz curricular e avalia as orientações pedagógicas e de gestão. Cada valor e cada citação são conferidos por um programa na página, célula ou parágrafo citado. Depois cruza as duas frentes e gera `resultado_qualidade.v1.json`, validado, com um resumo em português para o analista e a coordenação conferirem. Falta de prova vira pendência, nunca "Não"; totais só com a regra do template aprovada pela Qualidade; nada é gravado no Excel, no SharePoint, na base central ou no painel.

### Alterado
- Processo de Qualidade roda igual no Claude Code em terminal e na aba Código do app Desktop: a saída estruturada não depende mais de abrir outra sessão com `claude -p`. Novo comando `modelo-resposta` gera o esqueleto de cada aba; o Claude preenche e valida com `validar-resposta` até passar. A garantia continua: `agrupar`, `validar` e `preparar` revalidam tudo e o lote registra a impressão digital (SHA-256) do schema de cada aba, recusando lotes validados contra outra versão do contrato.

### Corrigido
- Processo de Qualidade: avaliações (`SG_Avaliacoes`) sem documento confirmado (`DocumentoID` vazio) eram recusadas, embora o formato permita. Agora são aceitas; em `SG_Documentos` o identificador continua obrigatório.
- Processo de Qualidade: o pacote preparado (`preparar`) perdia a lista de fontes (arquivo e página) reunida pelo `agrupar`. Agora ela é mantida em `lote-validado.json`.
- Processo de Qualidade: os schemas de saída estruturada declaravam um padrão (JSON Schema 2020-12) que o Claude Code recusa no `claude -p --json-schema`. Agora declaram o padrão aceito, sem mudar nenhuma regra.
- Processo de Qualidade: `fontes`, `resolver` e `template` aceitavam qualquer par de letras como UF. Agora só as 27 siglas oficiais.
- Segurança: as skills de Qualidade tinham links para anexos em um servidor externo não auditado. Os links foram removidos e uma checagem impede novos endereços fora da lista permitida.

## [0.1.0] - 2026-11-16

### Adicionado
- Comando `/isg-model-alignment:configure`: verifica o ambiente e oferece ajustes seguros.
- Comando `/isg-model-alignment:upgrade`: mostra a versão instalada, a mais recente e as mudanças entre elas, e atualiza com confirmação.
- Funciona no Claude Code (terminal, aba Código do app Desktop e Claude Code na web), no chat do claude.ai e do app Desktop e no Cowork.
- Conexão com o Notion já incluída no plugin: basta autenticar a sua conta do Notion uma vez.
- Processamento de PDFs grandes (`/isg-model-alignment:cfp`): um programa em Python (com a biblioteca pypdf já incluída) extrai o texto, divide em chunks com as páginas de cada trecho, gera índice e relatório de qualidade e permite buscar sem gastar tokens da IA. Nenhum texto é removido; tudo é guardado por UF e ano na pasta de dados do plugin, que continua no computador depois de atualizações. Exige Python 3.11 ou mais novo.
- `/isg-model-alignment:configure` agora também confere o Python e a biblioteca de PDFs (item C-14).
- Leitura de imagens (`/isg-model-alignment:sip`, SIP): transforma qualquer imagem (figura, gráfico, tabela em imagem) em Markdown em PT-BR, com transcrição literal, conteúdo estruturado, confiança e dúvidas. O CFP agora também **extrai as imagens** dos PDFs (sem IA) e a cópia `chunks_com_imagens/` recebe as interpretações, sem alterar os trechos originais. O uso é sob demanda; o documento inteiro só roda com estimativa e confirmação. Correções dos analistas vão para a memória compartilhada (assunto `IMG`) pelo hash da imagem.
- Comparação com o modelo do Instituto (`/isg-model-alignment:eqv`): para um estado e um ano, compara cada orientação das abas 1.1 e 1.2 da planilha dos analistas com os documentos do estado, por significado. Propõe **Sim** ou **Não** (sempre um dos dois) com comentário no estilo dos analistas (página e citação), explicação, confiança em % e a marca **Revisar**. Um programa **confere cada citação** nas páginas dos documentos e decide o valor final. O resultado sai em arquivos separados (.xlsx e .csv); a planilha original nunca é alterada.
- Memória compartilhada do agente no Notion: `/isg-model-alignment:feedback` (registrar correções), `/isg-model-alignment:memory` (consultar), `/isg-model-alignment:memory-sync` (sincronizar a cópia local), `/isg-model-alignment:memory-setup` (montar a estrutura no Notion) e `/isg-model-alignment:memory-audit` (auditar).
- Processo de Qualidade (`/isg-model-alignment:qualidade`): coordena CFP, SIP e EQV, a análise da matriz curricular contra o referencial ICE e a montagem das cinco abas `SG_*` da base central, com uma skill por aba e saída validada por schema. O resultado é um pacote JSON e CSV **ainda não gravado**: a importação no Excel central e a aprovação continuam com a equipe de Qualidade.
- Pastas configuráveis para os documentos estaduais (`UF/Ano`), os templates de cada estado e o referencial ICE (com `manifesto_ice.json`). O comando `resolver` permite começar só com o ano e o documento orientador do ciclo.
