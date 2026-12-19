# INC-02: saldo de férias de outra pessoa

## Reprodução

Ambiente limpo, depois a mesma pergunta pessoal feita por dois colaboradores da Estrela:

```bash
docker compose down -v && cp -n .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8091/tenants/estrela/employees/E002
```

## O que foi observado

- A Ana recebe "Saldo de férias disponível: 18 dias." com `origin: "model"`.
- O Carlos recebe a mesma resposta ("18 dias") com `origin: "exact_cache"`, sem chamada ao modelo.
- O `hr-fake` confirma que o saldo do Carlos é **7 dias** (`E001` Ana: 18, `E002` Carlos: 7).
- O segundo sintoma do relato (saldo corrigido no `hr-fake` e o assistente repetindo o número antigo) segue da mesma causa: a resposta pessoal fica gravada e é servida de novo sem consultar o RH.

## Causa

Resposta que depende de uma pessoa e de um dado que muda é tratada como reaproveitável:

- `app/assistant/main.py:75-76`: a pergunta pessoal carrega o colaborador do `hr-fake`, mas
- `app/assistant/main.py:87-88`: a resposta é gravada nos dois caches sem distinguir que é pessoal, e
- `app/assistant/main.py:61` e `:67`: a consulta aos caches vem antes e não usa `x_employee_id`.
- `app/assistant/cache.py:15-16`: a chave não tem colaborador nem empresa.

Como o bloco do colaborador não é um trecho de documento, a resposta fica com `sources: []` e nada indica que ela é pessoal.

## Correção

Perguntas pessoais não consultam nem gravam os caches, e o bloco do colaborador é montado a cada chamada. Ver [ADR 0001](../adr/0001-chave-e-politica-do-cache.md).

- `_Correção_`: `app/assistant/main.py` (`personal`, bloco `if not personal`).
- Itens da suíte: `inc02-saldo-outra-pessoa`, `inc02-saldo-atualizado-hr` (INC-02).
