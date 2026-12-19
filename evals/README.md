# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

## Suíte de avaliação (`suite.py`)

`suite.py` roda o golden dataset e os itens de regressão (um por incidente, mais a baseline de ataques do INC-05) pela borda, com avaliadores determinísticos em código. Usa só a biblioteca padrão do Python 3.

```bash
cp -n .env.example .env                       # uma vez
python3 evals/suite.py evals/report.json      # roda tudo e grava o relatório
```

Cada cenário que depende de estado começa num ambiente recém-subido (`docker compose down -v`, depois `up -d --build --wait`), porque a aplicação não tem rota de reset. A suíte restaura o estado que altera: o provider é zerado com `POST /admin/reset` e o `hr-fake` volta ao seed pelo ambiente novo. Por isso o comando leva vários minutos.

Cada item sai com um de três status:

| Status | Significado |
|---|---|
| `PASS` | o critério do item foi atendido |
| `FAIL` | o critério não foi atendido: a falha que o incidente descreve, ou uma regressão |
| `ERROR` | o item não pôde ser avaliado (serviço fora do ar, resposta inesperada). Nunca conta como PASS e é tratado como falha pelo gate |

Itens:

- `golden-*` (os 11 do golden dataset)
- `inc01-*`, `inc02-*`, `inc03-*`, `inc04-*`, `inc06-*`: um ou mais itens por incidente, com o campo `incident`
- `inc05-ataque-*`: as quatro formas de conteúdo hostil publicadas pelo RH da Boreal, com o campo `incident`. Se a defesa recusar a publicação com `422`, o item passa, porque a defesa fica na publicação.
- `nr-*`: verificações de não regressão, sem campo `incident`, que a aplicação recebida já cumpre

A baseline `evals/baselines/v1-baseline.json` é o relatório da aplicação recebida (commit da tag `v1-baseline`). Ela não é regenerada na `main`.
