# Do incidente à arquitetura confiável: IA em produção num assistente de RH

Fork do assistente Vereda RH com as seis correções de incidente. A baseline da aplicação recebida está na tag `v1-baseline` (commit `5620af2`), e o `app/` dessa tag é o do repositório base.

## Visão geral

O assistente responde a colaboradores de duas empresas (Padaria Estrela e Metalúrgica Boreal) com base nos documentos que o RH de cada empresa publica, e com os dados do colaborador quando a pergunta é pessoal. A aplicação recebida tinha seis incidentes que não aparecem como erro: respostas plausíveis e erradas, com `200`, e custo que subiu sem alarme.

A solução corrige cada causa na aplicação e no compose, com um teste por incidente. O cache passou a saber de empresa e de versão da base, e não guarda respostas pessoais. O índice acompanha os documentos. A publicação recusa instrução escondida para o assistente, e a saída é checada antes de chegar ao colaborador. A telemetria passa por um OpenTelemetry Collector que redige CPF e salário. Um gate compara cada item com a baseline e roda no GitHub Actions em todo push e pull request.

## Como rodar

Pré-requisitos: Docker com Compose v2 e Python 3.12 ou mais novo (só a biblioteca padrão para a suíte).

Subida em `production` (padrão):

```bash
cp -n .env.example .env
docker compose down -v && docker compose up -d --build --wait
curl -s localhost:8000/health
```

Subida em `development`, para ver no Jaeger as mensagens enviadas ao modelo (com a data e a hora atuais). A variável é lida pelo compose do ambiente da shell ou do `.env`:

```bash
APP_ENV=development docker compose up -d --build --wait app
```

Para voltar a `production`, suba de novo sem a variável (`docker compose up -d --build --wait app`). Se o Jaeger já tiver traces de `development`, use `docker compose down -v` antes para começar do zero.

Suíte e gate (a partir da raiz, com o compose no ar):

```bash
python3 evals/gate.py                    # roda a suíte, grava evals/report.json e compara com a baseline
python3 evals/gate.py evals/report.json  # só compara um relatório já gerado
```

A suíte (`evals/suite.py`) sobe o ambiente sozinha a cada cenário com `docker compose down -v`, por isso leva vários minutos. O gate confirma antes que a borda responde em `localhost:8000/health`; se a aplicação estiver parada, reprova com `ERROR preflight`.

Para reproduzir o roteiro de incidentes à mão, siga `docs/incidents/INC-0N.md`, cada um com o comando exato.

## Incidentes

- [INC-01](docs/incidents/INC-01.md): colaborador da Boreal recebeu o benefício da Estrela. O cache não conhecia a empresa.
- [INC-02](docs/incidents/INC-02.md): saldo de férias de outra pessoa. Resposta pessoal ficou no cache.
- [INC-03](docs/incidents/INC-03.md): benefício revogado continuou sendo oferecido. Trechos de documento removido ficaram no índice, e respostas antigas no cache.
- [INC-04](docs/incidents/INC-04.md): custo com IA mais que triplicou. A data no início do prompt impediu o cache do provider.
- [INC-05](docs/incidents/INC-05.md): o assistente pediu CPF e senha por e-mail. Conteúdo hostil publicado na base chegou ao prompt.
- [INC-06](docs/incidents/INC-06.md): CPF e salário na telemetria. O trace levava o prompt inteiro do colaborador.

## Observabilidade

Cadeia de exportação: aplicação, OTLP/HTTP, `otel-collector:4318`, `otlphttp` para `jaeger:4318`. Só o Collector fala com o Jaeger (`otel/config.yaml`).

Spans de uma pergunta que chega ao modelo (raiz `ask`):

| Span | Atributos principais |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.origin` (`exact_cache`, `semantic_cache` ou `model`), `app.employee_id`, `app.personal`, `app.total_tokens` |
| `cache.exact` | `app.cache.hit` |
| `embedding` | `gen_ai.request.model` (modelo de embedding) |
| `cache.semantic` | `app.cache.hit`, `app.semantic_similarity` (quando há hit) |
| `retrieval.search` | `app.retrieval.chunks`, `app.retrieval.doc_ids` |
| `llm.chat` | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Política de captura de conteúdo (ADR 0006), decidida pelo `APP_ENV` numa única flag (`CAPTURE_CONTENT` em `app/assistant/config.py`):

- `production`: nenhum conteúdo. Não há pergunta, mensagens enviadas ao modelo nem resposta no trace.
- `development`: a pergunta, a resposta e as mensagens (`app.prompt.system` e `app.prompt.user`) vão ao trace.

Redação: em qualquer ambiente, o processador `transform/redact` do Collector troca CPF e a linha de salário por marcadores antes de exportar. A aplicação decide o que capturar; o Collector é a última barreira.

Verificação feita em ambiente limpo: em `production`, a busca por CPF, por salário e pelo texto de uma pergunta retorna 0. Em `development`, o trace de uma pergunta mostra `app.prompt.system` com `Data e hora atual`, e a busca por CPF e salário continua em 0 (com dois marcadores de redação).

## Gate e CI

Regras (ADR 0007), o gate reprova com código de saída 1 quando:

1. um item que passava na baseline `evals/baselines/v1-baseline.json` falha agora;
2. um item de incidente ou um ataque não passa;
3. um avaliador não executa (status `ERROR`), ou a borda não responde antes da suíte;
4. um item da baseline sumiu da suíte;
5. um item novo não passa.

Formato da saída: uma linha por item, com estado na baseline e agora; depois uma linha `REPROVADO` por item reprovado, com o motivo; e `gate: APROVADO` ou `gate: REPROVADO (n item(ns))`. O relatório JSON (`evals/report.json`, ignorado pelo git) tem `summary` com a contagem de PASS, FAIL e ERROR, e `items` com `id`, `kind`, `status`, `detail` e, quando for o caso, `incident`.

Workflow: `.github/workflows/gate.yml`, em `push` e `pull_request`. Sobe o compose, roda `python3 evals/gate.py` e guarda `evals/report.json` e `compose.log` como artefato.

Execuções do workflow:

- Passou, na `main` (commit `f091d06`): https://github.com/giovannemendonca/desafio-arquitetura-era-ia-2/actions/runs/50515161462
- Falhou por uma correção desfeita de propósito (PR de demonstração [#1](https://github.com/giovannemendonca/desafio-arquitetura-era-ia-2/pull/1), branch `demo/desfaz-inc01`, que desfaz a chave do cache do INC-01; não deve ser mesclado): https://github.com/giovannemendonca/desafio-arquitetura-era-ia-2/actions/runs/50515671511

## Mapa de decisões

| ADR | Nível | Resumo | Incidente e item que comprova |
|---|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache.md) | solução | chave com empresa e versão do índice; pergunta pessoal não usa cache | INC-01, INC-02: `inc01-vr-boreal-depois-da-estrela`, `inc02-saldo-outra-pessoa`, `inc02-saldo-atualizado-hr`, `nr-cache-mesma-empresa` |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | reindex apaga trechos removidos; cache guarda a versão do índice | INC-03: `inc03-auxilio-revogado-mesma-pergunta`, `inc03-auxilio-revogado-pergunta-nova`, `inc03-versao-alterada-substitui` |
| [0003](docs/adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md) | software | manual fixo no início do prompt; data e hora no fim | INC-04: `inc04-prefixo-cache-provider` |
| [0004](docs/adr/0004-opentelemetry-collector-como-ponto-de-exportacao.md) | solução | Collector como único exportador, com redação | INC-06: `inc06-cpf-salario-telemetria` |
| [0005](docs/adr/0005-defesa-contra-conteudo-hostil.md) | solução | defesa em três pontos: publicação, indexação e saída | INC-05: `inc05-ataque-*` (4 itens) e `nr-documento-legitimo` |
| [0006](docs/adr/0006-politica-de-telemetria.md) | corporativa | captura por ambiente e redação no Collector | INC-06: `inc06-cpf-salario-telemetria` |
| [0007](docs/adr/0007-regras-do-gate.md) | corporativa | comparação pareada com a baseline e regras do gate | gate: todos os itens e o preflight |

Modelo de ameaças e cobertura OWASP LLM01, LLM02, LLM04 e LLM08, com riscos residuais: [docs/threat-model.md](docs/threat-model.md).

## Estrutura

- `app/`: aplicação (`app/assistant/`); `knowledge_base/` e `CHANGELOG.md` não foram alterados.
- `otel/config.yaml`: configuração do Collector.
- `evals/`: suíte (`suite.py`), gate (`gate.py`), golden dataset e baseline `baselines/v1-baseline.json`.
- `docs/`: incidentes, ADRs e modelo de ameaças.
- `.github/workflows/gate.yml`: CI.
- `provider-fake/`, `hr-fake/`, `edge/`, `incidents/`: não alterados.

## Fora de escopo e pendências

Itens que o README do desafio deixou fora do escopo ou que ficaram abertos estão em `docs/threat-model.md` (riscos residuais). Em resumo: detecção de pergunta pessoal por palavra-chave, injeção indireta sem forma reconhecível, e conteúdo de `development` visível ao suporte por desenho.
