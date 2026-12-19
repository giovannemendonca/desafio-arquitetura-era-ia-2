# 0006. Política de telemetria: captura por ambiente e redação no Collector

- Status: aceita
- Data: 2026-12-19
- Nível: corporativa

## Contexto

Os traces servem a dois públicos com necessidades opostas. O suporte precisa ver o que o assistente recebeu (as mensagens enviadas ao modelo) para investigar uma resposta. O DPO precisa que CPF e salário não fiquem espalhados em backend de observabilidade. A aplicação recebida gravava a pergunta, o prompt e a resposta em todo trace, em produção (INC-06). Esta política vale para outros sistemas da plataforma, por isso o nível é corporativo.

## Opções consideradas

1. Captura sempre ligada, com redação no backend. Expõe o conteúdo a quem lê o Jaeger em produção.
2. Captura sempre desligada. Tira do suporte o que ele precisa para investigar em desenvolvimento.
3. Captura decidida pelo ambiente (`APP_ENV`), com redação de dados pessoais no Collector em todos os ambientes.

## Decisão

Opção 3.

- `production` (padrão): nenhum conteúdo nos traces. Não há atributo com pergunta, mensagens enviadas ao modelo ou resposta. Os atributos de origem, empresa, colaborador, etapas e tokens continuam.
- `development`: as mensagens enviadas ao modelo (`app.prompt.system` e `app.prompt.user`, com a data e a hora atuais) e a resposta (`app.answer`) e a pergunta (`app.question`) são gravadas. Subir com `APP_ENV=development docker compose up -d --build --wait`. O `compose.yaml` lê `APP_ENV` do ambiente da shell ou do `.env`.
- Em qualquer ambiente, o Collector troca CPF e a linha de salário por marcadores antes de exportar (`transform/redact` em `otel/config.yaml`). A aplicação decide o que capturar; o Collector é a última barreira.

A flag é uma única: `CAPTURE_CONTENT = APP_ENV == "development"` em `app/assistant/config.py`.

## Consequências

- Melhora: em produção o trace não tem conteúdo; em desenvolvimento o suporte tem o prompt; em nenhum ambiente CPF ou salário chegam ao Jaeger.
- Piora: quem sobe a aplicação em `development` expõe conteúdo do colaborador no backend de traces. O procedimento de subida fica no README, e não deve ser usado em produção.
- Operação: a redação depende da forma exata do CPF (`000.000.000-00`) e do rótulo "Salário: R$". Mudança de formato no bloco do colaborador exige ajuste do processador. Um valor de salário sem o rótulo não seria redigido: o bloco do colaborador usa o rótulo, e a suíte confere a busca.

## Evidência

- `inc06-cpf-salario-telemetria`: a busca por CPF e salário no Jaeger retorna 0 em `production`.
- Em `production`: `curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -o "Quantos dias de férias eu tenho" | wc -l` retorna 0.
- Em `development`: o trace de uma pergunta mostra `app.prompt.system` com `Data e hora atual`, e a busca por CPF e salário continua em 0.
- Código: `app/assistant/config.py` (`CAPTURE_CONTENT`), `app/assistant/main.py` (atributos condicionais), `otel/config.yaml`.
