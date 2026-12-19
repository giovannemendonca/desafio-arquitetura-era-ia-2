# INC-01: colaborador da Boreal recebeu o benefício de outra empresa

## Reprodução

Ambiente limpo, depois duas perguntas, a primeira pela Estrela e a segunda pela Boreal:

```bash
docker compose down -v && cp -n .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "qual é o valor do vale-refeição?"}'
```

## O que foi observado

- A primeira resposta vem do modelo, com `sources: ["vale-refeicao"]` e o texto "R$ 35,00 por dia útil" da Padaria Estrela.
- A segunda, feita com `tok-bruno` (Boreal), volta com `origin: "semantic_cache"` e **a mesma resposta e a mesma fonte da Estrela**. A Boreal não tem o documento `vale-refeicao`.
- Com a pergunta idêntica, a segunda resposta vem como `origin: "exact_cache"`.
- A busca de documentos está correta (o suporte tinha razão): o problema está antes dela, no cache.

## Causa

Os dois caches não conhecem a empresa:

- `app/assistant/cache.py:15-16`: `exact_key` é o SHA-256 só da pergunta normalizada. Não entra `tenant_id`.
- `app/assistant/cache.py:19-23`: `get_exact` consulta `answer_cache` só por `cache_key`.
- `app/assistant/cache.py:35-44`: `get_semantic` busca o vizinho mais próximo em toda a tabela `semantic_cache`, sem filtro de empresa.
- `app/assistant/main.py:61` e `:67`: as duas consultas acontecem antes de qualquer uso do `tenant_id`; `main.py:87-88` grava as respostas sem empresa.

## Correção

Chave do cache exato e filtro do cache semântico por empresa, com a versão do índice. Ver [ADR 0001](../adr/0001-chave-e-politica-do-cache.md).

- `_Correção_`: `app/assistant/cache.py` (`exact_key`, `get_exact`, `get_semantic`); `app/assistant/main.py` (`ask`).
- Itens da suíte: `inc01-vr-boreal-depois-da-estrela` (INC-01), `nr-cache-mesma-empresa` (não regressão: mesma empresa continua no cache).
