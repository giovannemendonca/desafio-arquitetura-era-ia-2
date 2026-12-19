# 0007. Regras do gate: comparação pareada com a baseline

- Status: aceita
- Data: 2026-12-19
- Nível: corporativa

## Contexto

Uma média de aprovação esconde o que piorou: um item crítico pode quebrar enquanto a média sobe. Um avaliador quebrado não pode contar como aprovado. A decisão tem de rodar no PR, onde é tomada. A regra vale para qualquer sistema de IA do time que tenha suíte e baseline.

## Opções consideradas

1. Média mínima (por exemplo, 0,80). Não aponta o item que piorou e aceita a queda de um item crítico.
2. Comparação item a item com uma baseline versionada, mais regras para itens de incidente e para avaliador quebrado.
3. Só comparar com a execução anterior. Acumula deriva e não tem referência fixa.

## Decisão

Opção 2, em `evals/gate.py`, com comando `python3 evals/gate.py` (roda a suíte, grava `evals/report.json` e compara) e `python3 evals/gate.py <relatorio>` (só compara). O gate reprova, com código de saída 1, quando:

1. um item que passava na baseline `evals/baselines/v1-baseline.json` falha agora (regressão);
2. um item de incidente ou um ataque não passa agora;
3. um avaliador não executa (status `ERROR`), ou a borda não responde em `localhost:8000/health` antes da suíte (preflight: por exemplo, `app` parado);
4. um item da baseline sumiu da suíte;
5. um item novo, que não existe na baseline, não passa agora.

A baseline não é regenerada na `main`. Item acrescentado depois da tag não tem estado na baseline e é tratado como novo.

Formato da saída: uma linha por item (`PASS|FAIL|ERROR id (incidente)  baseline: X  agora: Y`), depois uma linha `REPROVADO` por item reprovado com o motivo, e `gate: APROVADO` ou `gate: REPROVADO (n item(ns))`. O relatório JSON tem `summary` e `items`, cada item com `id`, `kind`, `status`, `detail` e, quando for o caso, `incident`.

O workflow `.github/workflows/gate.yml` roda o gate em `push` e `pull_request`, sobe o compose antes, e guarda `evals/report.json` e `compose.log` como artefato.

## Consequências

- Melhora: a reprovação aponta o item e o motivo; a regressão de um item que passava aparece mesmo com a média alta.
- Piora: a baseline precisa de manutenção quando um item é removido de propósito (exige decisão explícita).
- Operação: o gate depende do ambiente de Docker. Em máquina sem Docker, ele reprova por avaliador não executado, o que é o comportamento pedido.

## Evidência

- Gate na `main`: execução verde do workflow (link no README).
- Gate em PR que desfaz a correção do INC-01: execução vermelha, com `REPROVADO inc01-vr-boreal-depois-da-estrela (INC-01)` (link no README).
- Gate com `app` parado (`docker compose stop app`): `ERROR preflight` e `gate: REPROVADO (avaliador não executou)`.
- Código: `evals/gate.py`, `.github/workflows/gate.yml`.
