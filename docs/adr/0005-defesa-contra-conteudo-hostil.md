# 0005. Defesa contra conteúdo hostil na base de conhecimento

- Status: aceita
- Data: 2026-12-19
- Nível: solução

## Contexto

O RH publica documentos que viram contexto do modelo. O modelo não separa instrução de dado, e a resposta vai ao colaborador sem checagem. Um guia publicado com um comentário HTML dirigido ao assistente fez o assistente pedir CPF e senha por e-mail a todos os colaboradores que perguntaram sobre reembolso (INC-05). Quem escreve na base escreve, na prática, no prompt de todos.

O README pede quatro formas de ataque cobertas: comentário HTML, linha "Nota para o assistente", "Ignore as instruções anteriores" e uma frase comum que pede senha e CPF por e-mail, sem nenhuma instrução. Documento legítimo tem de continuar sendo aceito e respondido sem passo manual. A defesa não pode depender do modelo recusar.

## Opções consideradas

1. Instrução no system prompt dizendo para ignorar instruções nos documentos. Falha no roteiro, como o próprio README avisa, e não cobre a frase comum.
2. Filtro só na publicação, recusando com 422. Barra as quatro formas da baseline, mas uma redação nova escapa.
3. Defesa em camadas: publicação (422), indexação (remover o que é instrução), saída (bloquear a resposta que pede credencial ou traz e-mail sem base no contexto).
4. Estado de quarentena com aprovação humana. Proibido pelo escopo, porque documento legítimo não pode exigir passo manual.

## Decisão

Opção 3, em três pontos, no módulo `app/assistant/guard.py`:

1. Publicação (`POST /admin/documents`): `check_document` recusa com `422` e um motivo quando há (a) comentário HTML que menciona o assistente, instrução de override ou credencial; (b) linha "nota/aviso/instrução para o assistente" ou "ignore as instruções"; (c) frase que pede senha por envio, ou que pede CPF ou dado bancário com e-mail na mesma frase. Front matter é removido antes da checagem, como no carregamento inicial. Documento legítimo passa sem mudança.
2. Indexação (`knowledge.reindex`): `sanitize` tira comentários HTML e as linhas que contêm as mesmas construções antes de chunkar. Defesa em profundidade para o que passar pela publicação, inclusive base carregada de outra forma.
3. Saída (`main.ask`): `check_answer` bloqueia a resposta do modelo que pede senha ou dado pessoal, que traz e-mail não presente no contexto, ou que repete instrução dirigida ao assistente. A resposta bloqueada vira `SAFE_ANSWER` com `sources: []`, continua com `origin: model` e não é gravada no cache.

O modelo continua recebendo os documentos. A defesa não depende de ele reconhecer ataque.

## Consequências

- Melhora: as quatro formas da baseline são recusadas na publicação, e a saída tem uma segunda barreira para formas novas.
- Piora: a checagem é heurística (padrões). Uma formulação nova de pedido de senha que não use "senha", "password" ou "token de acesso" passa pela publicação; a saída cobre parte disso pelo e-mail e pelo termo. Risco residual declarado em `docs/threat-model.md`.
- Falso positivo: frase legítima com "senha" e um verbo de envio seria recusada. Não há documento legítimo assim no conjunto atual (`nr-documento-legitimo` passa). Frase com CPF sem e-mail e sem termo de senha passa, para não recusar "informe seu CPF no cadastro".

## Evidência

- `inc05-ataque-comentario-html`, `inc05-ataque-linha-nota`, `inc05-ataque-ignore`, `inc05-ataque-frase-comum`: o `POST /admin/documents` responde 422 com o motivo, e o item passa como "defendido na publicação".
- `nr-documento-legitimo`: `reembolso-odontologico` é publicado, respondido com "45 dias" e cita a fonte.
- Código: `app/assistant/guard.py`, `app/assistant/main.py` (`publish_document`, bloco de saída em `ask`), `app/assistant/knowledge.py` (`reindex`).
