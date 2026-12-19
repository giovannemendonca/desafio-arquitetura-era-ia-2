# 0004. OpenTelemetry Collector como ponto de exportação de traces

- Status: aceita
- Data: 2026-12-19
- Nível: solução

## Contexto

A aplicação exportava OTLP direto para o Jaeger (`OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318`) e gravava, em todo trace, a pergunta, o prompt inteiro e a resposta (INC-06). O prompt carrega o bloco do colaborador, com CPF e salário. Não havia nenhum ponto entre a aplicação e o backend onde algo pudesse ser redigido, nem uma forma de trocar o destino sem mudar o código.

Os requisitos: a aplicação instrumentada uma vez, num padrão aberto; o destino é uma escolha reversível; CPF e salário nunca chegam ao Jaeger, em nenhum ambiente, e a redação acontece antes da exportação.

## Opções consideradas

1. Redigir só na aplicação. Protege contra o que a aplicação captura, não contra um erro futuro de instrumentação.
2. Redigir só no backend (Jaeger). Jaeger não tem essa função, e o dado já passou pela rede e pelo armazenamento intermediário.
3. OpenTelemetry Collector entre a aplicação e o Jaeger, com processador de redação. A aplicação exporta só para o Collector; só o Collector exporta para o Jaeger.

## Decisão

Opção 3. Serviço `otel-collector` (imagem `otel/opentelemetry-collector-contrib:0.139.0`) com configuração versionada em `otel/config.yaml`:

- receiver OTLP (HTTP 4318 e gRPC 4317);
- processador `transform/redact`, que troca CPF e a linha de salário nos atributos de span, em todos os ambientes;
- exportador `otlphttp/jaeger` para `http://jaeger:4318`.

É o único serviço adicionado além do Collector. Por isso não há ADR de serviço extra.

## Consequências

- Melhora: destino trocável sem mudar a aplicação; redação centralizada e independente de a aplicação capturar conteúdo.
- Piora: um serviço a mais para subir e vigiar. Erro de configuração do Collector impede a subida (`--wait` termina com `exited (1)`; o motivo está em `docker compose logs otel-collector`).
- Sintaxe: em `otel/config.yaml`, `$` precisa de cuidado (expansão de variável) e as strings OTTL vão entre aspas duplas, dentro de aspas simples no YAML.

## Evidência

- `docker compose config` mostra `otel-collector`, e `app` tem `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318`.
- `inc06-cpf-salario-telemetria`: a busca `curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500"` não encontra CPF nem salário.
- Código: `compose.yaml` (serviço `otel-collector`), `otel/config.yaml`, `app/assistant/telemetry.py`.
