# 0003. Estrutura do prompt para o cache de prompt do provider

- Status: aceita
- Data: 2026-12-19
- Nível: software

## Contexto

O provider cobra menos pela parte da entrada que já foi vista em uma chamada recente, desde que ela seja um prefixo comum de pelo menos 1.024 tokens (ver `provider-fake/README.md`). Em 12/08 o assistente passou a pôr a data e a hora no início da mensagem de sistema (`app/CHANGELOG.md`). Como a data muda a cada chamada, o primeiro trecho já diferia e nenhum prefixo comum sobrava: `cached_tokens` ficava em 0 e o custo diário saltou de US$ 1,59 para US$ 5,43 (INC-04).

O requisito: a data e a hora continuam em toda chamada, e chamadas seguidas reaproveitam o manual.

## Opções consideradas

1. Tirar a data do prompt. Quebra a feature de 12/08, que é requisito.
2. Pôr a data no fim da mensagem de sistema, depois do manual. O prefixo estável passa a ser o manual inteiro.
3. Pôr a data numa mensagem separada no fim da conversa. Mesmo efeito da opção 2, com mais uma mensagem por chamada.

## Decisão

Opção 2. `system_prompt()` devolve `MANUAL + "\nData e hora atual: ...\n"`. O manual tem 5.759 caracteres, cerca de 1.439 tokens pela regra do provider (caracteres/4), acima do mínimo de 1.024. Com o prefixo de 1.408 tokens em blocos de 128, a segunda chamada reaproveita 1.408 tokens.

Regra para quem editar o prompt: nada que mude a cada chamada entra antes do fim do manual. Perguntas, contexto e data vêm depois.

## Consequências

- Melhora: a parte fixa da entrada é cobrada a US$ 0,25 por milhão, em vez de US$ 2,50, nas chamadas seguidas dentro de 5 minutos.
- Piora: se o manual for encurtado abaixo de 1.024 tokens, o cache para de funcionar sem erro. Isso precisa ser vigiado: `cached_tokens` em `/admin/calls` ou o atributo `gen_ai.usage.cache_read.input_tokens` no trace.
- Operação: a data continua no trace em `development` (`app.prompt.system`), e não deve ser removida para "ganhar" cache.

## Evidência

- `inc04-prefixo-cache-provider`: a segunda chamada `answer` tem `cached_tokens` = 1408 (mínimo 1024). Comando: `curl -s "localhost:8090/admin/calls?last=10"`.
- Trace em `development`: `app.prompt.system` termina com `Data e hora atual: ...`.
- Código: `app/assistant/prompt.py` (`system_prompt`).
