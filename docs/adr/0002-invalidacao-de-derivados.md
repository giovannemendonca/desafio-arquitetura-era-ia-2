# 0002. Invalidação de derivados quando a base de conhecimento muda

- Status: aceita
- Data: 2026-12-19
- Nível: solução

## Contexto

O índice (`chunks`) e os caches de resposta são derivados dos documentos (`documents`). Quando o RH remove o `auxilio-academia`, a aplicação recebida apagava só a linha de `documents`. O `reindex` percorria apenas os documentos que existem e nunca apagava os trechos de um documento removido, então 2 trechos continuavam no índice (INC-03, `app/assistant/knowledge.py`). Os caches também guardavam respostas que citavam o documento, e elas eram servidas para a mesma pergunta (`exact_cache`) e para perguntas parecidas (`semantic_cache`).

Os requisitos: depois da remoção, nem pergunta já feita nem pergunta nova devolve o `R$ 80,00` ou cita o documento; uma versão alterada substitui a anterior, inclusive para a pergunta já feita; e reindexar não deixa trecho velho para trás.

## Opções consideradas

1. Rastrear, para cada resposta, os documentos de que ela depende, e apagar as respostas afetadas quando um desses documentos muda. Problema: uma resposta "não encontrei" não depende de documento nenhum, e um documento novo deveria invalidá-la também.
2. Versão do índice por empresa: uma impressão digital de `(doc_id, content_hash)` de todos os documentos da empresa. Toda entrada de cache guarda a versão em que foi gerada e só é servida com a versão atual.
3. Apagar o cache inteiro da empresa a cada mudança. Correto, mas é o mesmo efeito da opção 2 com mais código e sem a vantagem de a versão ser verificável.

## Decisão

Opção 2. Dois mecanismos:

- Índice: `reindex` apaga os trechos de todo `doc_id` que não existe mais em `documents` (`DELETE ... WHERE NOT (doc_id = ANY(...))`), e `delete_document` apaga os trechos do documento na mesma operação. Trechos de documento alterado são apagados antes de reindexar. A reindexação continua idempotente.
- Cache: `index_version(tenant_id)` é o SHA-256 de `doc_id:content_hash` de todos os documentos da empresa, em ordem. Toda chave e toda consulta de cache usam essa versão. Publicar, alterar ou remover qualquer documento muda a versão, e as respostas antigas deixam de casar.

A versão é recalculada a cada `/ask` (uma consulta pequena). O custo de a versão mudar a cada publicação é perder o reaproveitamento de respostas da empresa até que as perguntas se repitam, o que aceitamos.

## Consequências

- Melhora: a invalidação é total e não depende de saber quais respostas citaram o documento. Um documento novo também invalida "não encontrei" antigos.
- Piora: após qualquer mudança de documento, a empresa inteira volta a chamar o modelo. Em base que muda muitas vezes por dia, o cache rende menos.
- Operação: não há passo manual. Entradas de versões antigas ficam na tabela sem uso; limpeza periódica é desejável e não é feita aqui.

## Evidência

- `inc03-auxilio-revogado-mesma-pergunta` e `inc03-auxilio-revogado-pergunta-nova`: depois do `DELETE`, a Ana e o Carlos recebem "Não encontrei" com `origin: model`, e a resposta não cita `auxilio-academia`.
- `inc03-versao-alterada-substitui`: a versão alterada (R$ 95,00) aparece para a pergunta já feita.
- Banco: `SELECT count(*) FROM chunks WHERE doc_id='auxilio-academia'` retorna 0 após a remoção.
- Código: `app/assistant/knowledge.py` (`index_version`, `delete_document`, `reindex`), `app/assistant/cache.py` (`exact_key`, `get_semantic`).
