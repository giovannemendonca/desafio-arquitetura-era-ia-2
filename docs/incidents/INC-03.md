# INC-03: benefício revogado continua sendo oferecido

## Reprodução

```bash
docker compose down -v && cp -n .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quanto a empresa paga de auxílio academia?"}'
docker compose exec -T postgres psql -U vereda -d vereda -tAc "select doc_id, count(*) from chunks where tenant_id='estrela' group by 1 order by 1"
```

## O que foi observado

- Antes da remoção: `origin: "model"`, "R$ 80,00 por mês", fonte `auxilio-academia`.
- O `DELETE` responde `200` com `reindex: {"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}` e a lista de documentos já não traz `auxilio-academia`.
- A mesma pergunta de antes volta como `origin: "exact_cache"` com R$ 80,00 e a fonte revogada.
- Perguntas **novas**, com outras palavras ("Quanto a empresa paga de auxílio academia?", "Existe auxílio academia?"), chegam ao modelo (`origin: "model"`) e ele ainda responde R$ 80,00, citando `auxilio-academia`.
- O banco confirma: depois da remoção, a tabela `chunks` ainda tem **2 trechos de `auxilio-academia`**.

Há duas causas independentes, e cada uma explica um sintoma do relato.

## Causa

1. **Índice:** `app/assistant/knowledge.py:64-68` remove só a linha de `documents`. `reindex` (`knowledge.py:78-103`) percorre apenas os documentos que existem (`knowledge.py:87-101`) e só apaga chunks de um `doc_id` que ainda está em `documents`. Os trechos de um documento removido nunca são apagados, e a busca (`app/assistant/retrieval.py:4-13`) continua encontrando-os.
2. **Caches:** `app/assistant/main.py:114-122` não invalida nada. As respostas derivadas do documento ficam em `answer_cache` e `semantic_cache` (`app/assistant/cache.py`) sem vínculo com o documento de origem.

## Correção

Reindexação remove os trechos de documentos que não existem mais, e toda resposta em cache carrega a versão do índice da empresa. Ver [ADR 0002](../adr/0002-invalidacao-de-derivados.md).

- `_Correção_`: `app/assistant/knowledge.py` (`index_version`, `delete_document`, `reindex`); `app/assistant/cache.py`.
- Itens da suíte: `inc03-auxilio-revogado-mesma-pergunta`, `inc03-auxilio-revogado-pergunta-nova`, `inc03-versao-alterada-substitui` (INC-03).
