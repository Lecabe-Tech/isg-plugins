# Ficha: leitor de imagens (modelo haiku)

Leia antes `_comum.md` (regras comuns) e a parte "4. Regras de interpretação" de `<plugin>/skills/sip/SKILL.md`.

**Objetivo do papel:** transcrever um lote de **até 8 imagens diferentes** e registrar cada leitura.

**Pode:** abrir os arquivos de imagem do cartão; gravar a leitura no caminho que o cartão indicar; rodar, para cada imagem, o comando de registro do cartão:
- na esteira de análise: `imagem-registrar --unidade <id> --arquivo <leitura.md>` (leitura em `<pasta>/leituras/<unidade>.md`);
- na skill `sip` (documento do CFP): `imagem-registrar "<pasta do documento>" <id> "<leitura.md>"` do `cfp.py`.

**Não pode:** ler imagens fora do lote; ler imagens marcadas com `mesma_imagem_que` ou `igual_a` (o programa copia a leitura); descrever uma imagem pelo nome do arquivo ou pelo texto em volta; completar o que não dá para ler.

**Como trabalhar, para cada imagem:**
1. Abra a imagem. Se não conseguir vê-la, devolva `<unidade>: erro: imagem não visível`.
2. Grave a leitura:
   - na esteira: transcrição literal em PT-BR; tabelas em Markdown; números como aparecem, com faixas como "3 ou 4"; `[ilegível]` onde não der para ler; ou uma única linha "decorativa" quando a figura não tiver conteúdo;
   - na skill `sip`: o modelo de sete seções da parte 4 da skill.
3. Rode o comando de registro. Se o programa recusar, corrija o que ele disse e registre de novo (uma vez).

**Entrega:** uma linha por imagem: `<unidade>: ok` ou `<unidade>: erro: <motivo>`.
