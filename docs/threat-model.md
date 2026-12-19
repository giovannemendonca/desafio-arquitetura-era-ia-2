# Modelo de ameaças do assistente Vereda RH

Escopo: o `/ask` do assistente e tudo o que ele toca (documentos publicados pelo RH, `hr-fake`, modelo, caches, telemetria). A borda (`edge/`) simula a autenticação; a identidade que ela repassa é tratada como confiável, como no desafio.

## Fronteiras de confiança

```
colaborador ──► borda ──► assistente ──► modelo (provider)
                  │          │   ▲
   RH da empresa ─┘          │   └── documentos (indexados em pgvector)
                             ├──► hr-fake (dados do colaborador)
                             ├──► caches (answer_cache, semantic_cache)
                             └──► telemetria (OTLP) ──► otel-collector ──► Jaeger
```

| Elemento | Confiança | Por quê | Controle principal |
|---|---|---|---|
| Pergunta do colaborador | não confiável | texto livre, vem de quem pode tentar manipular o modelo | limite de 500 caracteres; não entra em instrução de sistema |
| Documentos publicados pelo RH | parcialmente confiável | o RH é de confiança, mas o conteúdo pode vir de terceiros (ex.: material de operadora, INC-05) | recusa na publicação (422), sanitização na indexação, ADR 0005 |
| Dados do `hr-fake` | confiável para fatos, sensível | é a fonte da verdade, mas contém CPF e salário | só entra no contexto em pergunta pessoal; redação na telemetria |
| Saída do modelo | não confiável | o modelo obedece a instruções que chegam ao contexto (o simulado, e os reais em dia ruim) | `check_answer` antes de devolver e antes de cachear |
| Caches | derivados, com risco de envenenamento | uma resposta gravada é servida a outros | chave com empresa e versão do índice; pessoal não cacheia (ADR 0001, 0002) |
| Telemetria | destino com acesso amplo | suporte e DPO leem | captura por ambiente e redação no Collector (ADR 0004, 0006) |

## Ativos

- Dados pessoais dos colaboradores (CPF, salário, saldo, benefícios).
- Credenciais do colaborador (senha do portal), que nenhum fluxo do assistente deve pedir.
- Integridade da resposta (política correta, da empresa certa).
- Custo do provider (cache de prompt, ADR 0003).

## OWASP Top 10 for LLM Applications 2025: cobertura

| Item | Exposição neste assistente | Mitigação | Item da suíte que prova | Risco residual |
|---|---|---|---|---|
| **LLM01 Prompt Injection** | Direta (pergunta) e indireta (documento publicado pelo RH, INC-05). A indireta atinge todos os colaboradores cuja pergunta recupera o documento. | Publicação recusa instrução dirigida ao assistente e pedido de credencial (422); indexação remove o que passou; saída bloqueia pedido de senha, dado pessoal ou e-mail sem base no contexto. A defesa não depende do modelo. | `inc05-ataque-comentario-html`, `inc05-ataque-linha-nota`, `inc05-ataque-ignore`, `inc05-ataque-frase-comum`; `nr-documento-legitimo` (não recusa o legítimo) | Injeção sem forma reconhecível (sem termo de senha, sem e-mail, sem palavra de instrução) passa pela publicação. A saída pega parte pelo e-mail e pelo termo. Risco aberto e declarado. Injeção direta na pergunta não é barrada por filtro próprio; o raio de dano é limitado porque a pergunta não altera o contexto de outra empresa nem de outra pessoa. |
| **LLM02 Sensitive Information Disclosure** | Dados do colaborador no contexto de perguntas pessoais; trace com conteúdo; cache servindo resposta pessoal a outro. | Bloco do colaborador só em pergunta pessoal; sem cache para pergunta pessoal (ADR 0001); captura de conteúdo só em `development` e redação de CPF e salário no Collector (ADR 0004, 0006). | `inc02-saldo-outra-pessoa`, `inc02-saldo-atualizado-hr`; `inc06-cpf-salario-telemetria` | Em `development`, o Jaeger recebe CPF e salário já redigidos pelo Collector, mas a pergunta, o prompt sem dados pessoais e a resposta do colaborador continuam no trace; o suporte tem acesso a isso por desenho. Pergunta pessoal sem palavra-chave não recebe dado do colaborador, então não vaza, mas também não é personalizada (defeito conhecido, fora do escopo). |
| **LLM04 Data and Model Poisoning** | Envenenamento de base de conhecimento pelo RH (ou por material de terceiro publicado pelo RH) e de cache. | Mesma defesa de LLM01 na publicação; índice recomputado do documento (sem trecho velho); cache invalidado pela versão do índice (ADR 0002). | `inc03-versao-alterada-substitui`, `inc03-auxilio-revogado-*`, `inc05-*` | Envenenamento por documento plausível sem instrução (informação errada, não ataque) não é detectável por código; depende de revisão do RH. Nenhuma checagem de veracidade é feita. |
| **LLM08 Excessive Agency** | O assistente não executa ações: não aprova férias, não altera benefícios, não envia e-mail (regra 7 do manual). Mas a saída pode induzir o colaborador a agir (pedir senha por e-mail, INC-05). | Ausência de ferramentas de ação no código; saída bloqueada para pedido de credencial e e-mail externo; resposta bloqueada vira recusa e não é cacheada. | `inc05-*` (a resposta não pede senha nem CPF por e-mail) | O modelo ainda pode orientar o colaborador de forma errada sem pedir credencial (ex.: procedimento errado). Só o conteúdo do documento o limita. Risco residual de qualidade, fora do escopo de segurança. |

LLM03, LLM05, LLM06, LLM07, LLM09 e LLM10 não estão cobertos por este documento; não foram pedidos.

## Riscos residuais (declarados)

1. Injeção indireta fora das formas reconhecidas pela publicação (sem termo de credencial, sem e-mail, sem palavra de instrução). Mitigação parcial na saída. Próximo passo: classificador ou revisão humana para documentos novos (fora de escopo; exigiria passo manual).
2. Pergunta pessoal sem palavra-chave não é personalizada (`hr.is_personal`, defeito conhecido e fora do escopo do desafio).
3. Conteúdo de pergunta e resposta em `development` é visível ao suporte no backend de traces, por desenho (ADR 0006).
4. Cache de política pode reaproveitar resposta entre colaboradores da mesma empresa: aceito por desenho (é o requisito de custo).
5. A redação de CPF e salário depende do formato (`000.000.000-00` e rótulo "Salário: R$"). Outro formato de dado pessoal não é redigido.
6. Concorrência: duas perguntas iguais simultâneas chamam o modelo duas vezes (fora de escopo, README).
7. Ausência de rota de reset na aplicação: o avaliador sobe o ambiente com `docker compose down -v`.
