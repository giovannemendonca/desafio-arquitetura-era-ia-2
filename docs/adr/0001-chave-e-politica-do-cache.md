# 0001. Chave e política do cache de respostas

- Status: aceita
- Data: 2026-12-19
- Nível: solução

## Contexto

O assistente tinha dois caches de resposta (`answer_cache`, chave pela pergunta normalizada, e `semantic_cache`, busca por vizinho mais próximo no pgvector) que não conheciam a empresa nem o colaborador. Dois incidentes saíram disso:

- INC-01: a pergunta do Bruno (Boreal) foi respondida com o `vale-refeicao` da Padaria Estrela, vindo do cache semântico. A Boreal não tem esse documento.
- INC-02: o saldo de férias da Ana (18 dias) foi servido ao Carlos (7 dias), pelo cache exato. A resposta pessoal depende da pessoa e de um dado que muda no RH, e foi gravada como se fosse política da empresa.

Os dois caches têm de continuar existindo: o README exige que a mesma pergunta de política feita por outro colaborador da mesma empresa venha do cache (`nr-cache-mesma-empresa`). Desligar o cache resolveria os incidentes e devolveria o custo do INC-04.

## Opções consideradas

1. Desligar os dois caches. Resolve INC-01 e INC-02, quebra o requisito de custo e de latência.
2. Incluir a empresa na chave e filtrar o cache semântico pela empresa; tratar perguntas pessoais como não cacheáveis.
3. Incluir empresa e colaborador na chave de tudo. Resolve INC-02, mas separa o cache por pessoa e elimina o reaproveitamento de política entre colaboradores da mesma empresa.

## Decisão

Opção 2, com duas regras:

- Toda entrada de cache tem `tenant_id` e `index_version` (ver ADR 0002). A chave exata é `sha256(tenant_id, index_version, pergunta normalizada)`. O cache semântico filtra por `tenant_id` e `index_version` antes de ordenar por distância.
- Perguntas pessoais (`x_employee_id` presente e `hr.is_personal` verdadeiro) não consultam nem gravam nenhum dos dois caches. Elas são geradas a cada vez com o bloco do colaborador vindo do `hr-fake`.

Resposta política é a mesma para o colaborador da mesma empresa, por isso a chave não inclui o colaborador. Resposta pessoal depende da pessoa e do dado atual, por isso não é cacheada.

## Consequências

- Melhora: nenhuma empresa recebe resposta de outra, e nenhuma pessoa recebe a resposta pessoal de outra ou um saldo antigo.
- Custo: perguntas pessoais sempre chegam ao modelo. Aumenta a fatura por pergunta pessoal, que é uma parcela pequena do tráfego.
- Operação: a palavra-chave de `hr.is_personal` passa a decidir o que é cacheável. Um falso negativo (pergunta pessoal sem palavra-chave) não vaza dados, porque o bloco do colaborador só entra no contexto quando a pergunta é pessoal; ele apenas deixa de ser personalizado. Esse ponto é defeito conhecido fora do escopo (README, Fora de escopo).

## Evidência

- `inc01-vr-boreal-depois-da-estrela`: a Boreal recebe a resposta da Boreal, sem `R$ 35,00` e sem `vale-refeicao`.
- `nr-cache-mesma-empresa`: o Carlos recebe `origin: exact_cache` e `/admin/calls` não mostra chamada `answer` nova.
- `inc02-saldo-outra-pessoa`: Carlos recebe 7 dias, com `origin: model`.
- `inc02-saldo-atualizado-hr`: depois de `PATCH` no `hr-fake`, a pergunta seguinte mostra 12 dias.
- Código: `app/assistant/cache.py` (`exact_key`, `get_semantic`), `app/assistant/main.py` (`personal`, bloco `if not personal`).
