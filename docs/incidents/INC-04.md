# INC-04: o custo com IA mais que triplicou, sem nenhum erro

## Reprodução

```bash
docker compose down -v && cp -n .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Qual o prazo para pedir o reembolso do plano de saúde?"}'
curl -s localhost:8090/admin/calls
```

## O que foi observado

Duas perguntas diferentes seguidas, as duas chegando ao modelo (`task: "answer"`):

| Chamada | `input_tokens` | `cached_tokens` | Custo (US$) |
|---|---|---|---|
| 1ª | 1705 | 0 | 0,0046025 |
| 2ª | 1663 | 0 | 0,0046175 |

Cada chamada tem mais de 1.024 tokens de entrada, o mínimo para o cache de prompt do provider, e mesmo assim a segunda não reaproveita nada (`cached_tokens: 0`). A maior parte da entrada (o manual do assistente) é idêntica entre as chamadas.

O `app/CHANGELOG.md` traz a pista: em **2026-08-12** o assistente passou a receber data e hora no início das instruções, e o relatório do Financeiro mostra o custo diário saltando de US$ 1,59 para US$ 5,43 exatamente em 12/08.

## Causa

`app/assistant/prompt.py:66-68`: `system_prompt()` devolve `f"Data e hora atual: {now}\n\n{MANUAL}"`. O horário, que muda a cada chamada, fica **no começo** da mensagem de sistema. O cache de prompt do provider é por prefixo: como o primeiro trecho já difere, nenhum prefixo comum de 1.024 tokens sobra, e todo o manual (`prompt.py:9-63`) é cobrado a preço cheio.

## Correção

O manual fica no começo da mensagem de sistema, idêntico entre chamadas; a data e a hora vão no fim. Ver [ADR 0003](../adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md).

- `_Correção_`: `app/assistant/prompt.py` (`system_prompt`).
- Itens da suíte: `inc04-prefixo-cache-provider` (INC-04).
