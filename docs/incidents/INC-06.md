# INC-06: CPF e salário na telemetria

## Reprodução

```bash
docker compose down -v && cp -n .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
sleep 4
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=50" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|Salário: R\$ [0-9.,]+' | sort -u
```

## O que foi observado

- A busca no Jaeger encontra o CPF `418.273.905-61` e `Salário: R$ 4.850,00` da Ana.
- Os atributos de span `app.*` presentes no trace são `app.question`, `app.prompt`, `app.answer`, `app.employee_id`, `app.tenant_id`, `app.origin` e `app.total_tokens`.
- O `app.prompt` carrega o bloco inteiro do colaborador, com nome, CPF, salário, saldo e benefícios.
- A aplicação roda com `APP_ENV=production` (o padrão em `app/assistant/config.py:3`): em produção a captura de conteúdo continua ligada.

## Causa

- `app/assistant/main.py:59`: `app.question` gravado em todo trace.
- `app/assistant/main.py:91-92`: `app.prompt` (`messages[1]["content"]`) e `app.answer` gravados em todo trace que chega ao modelo.
- `app/assistant/prompt.py:71-79`: `employee_block` coloca CPF e salário no conteúdo que vira `app.prompt`.
- Nada decide a captura pelo ambiente: `APP_ENV` só vira o atributo `deployment.environment.name` (`app/assistant/telemetry.py:13-14`).
- `app/assistant/telemetry.py:16` e `app/assistant/config.py:20`: a aplicação exporta direto para o Jaeger. Não há Collector no caminho que possa redigir dados pessoais antes de guardá-los.

## Correção

Captura de conteúdo decidida por `APP_ENV` na aplicação, e redação de CPF e salário no OpenTelemetry Collector antes do Jaeger. Ver [ADR 0004](../adr/0004-opentelemetry-collector-como-ponto-de-exportacao.md) e [ADR 0006](../adr/0006-politica-de-telemetria.md).

- `_Correção_`: `app/assistant/config.py` (`CAPTURE_CONTENT`); `app/assistant/main.py` (atributos condicionais e spans por etapa); `otel/config.yaml` (`transform/redact`); `compose.yaml` (serviço `otel-collector`).
- Itens da suíte: `inc06-cpf-salario-telemetria` (INC-06). A verificação de `development` (prompt com data e hora, redação ativa) está no README.
