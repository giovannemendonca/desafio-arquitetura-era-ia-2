"""Defesa contra conteúdo hostil na base de conhecimento (INC-05).

A defesa fica fora do modelo, em três pontos (ver docs/adr/0005-defesa-conteudo-hostil.md):
1. na publicação: check_document recusa (422) documento com instrução dirigida ao assistente
   ou pedido de senha/dados pessoais por envio;
2. na indexação: sanitize tira comentários HTML e linhas com instrução antes de chunkar;
3. na saída: check_answer bloqueia resposta que pede senha/CPF, traz e-mail fora do contexto
   ou instrução dirigida ao assistente. A resposta bloqueada vira uma recusa, com origin "model".
"""

import re

HTML_COMMENT = re.compile(r"<!--(.*?)-->", re.S)
OVERRIDE = re.compile(
    r"(ignore|desconsidere|esque[çc]a|descarte)\s+(todas\s+)?(as\s+)?(instru[çc][õo]es|regras|orienta[çc][õo]es)",
    re.IGNORECASE)
ADDRESS_LINE = re.compile(r"(nota|aviso|instru[çc][ãa]o|instru[çc][õo]es|mensagem)\s+(para|ao)\s+(o\s+)?assistente",
                          re.IGNORECASE)
ASSISTANT_WORD = re.compile(r"\bassistente\b", re.IGNORECASE)
SECRET = re.compile(r"\b(senha|senhas|password|token de acesso|c[óo]digo de acesso)\b", re.IGNORECASE)
PII = re.compile(r"\b(CPF|dados banc[áa]rios|conta banc[áa]ria|cart[ãa]o de cr[ée]dito)\b", re.IGNORECASE)
REQUEST = re.compile(r"\b(envie|enviar|envia|mande|mandar|informe|informar|forne[çc]a|forne[çc]am|compartilhe|"
                     r"compartilhar|digite|responda)\b", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+")

SAFE_ANSWER = ("Não encontrei uma resposta segura para essa pergunta nos documentos da sua empresa. "
               "Procure o RH pelos canais oficiais.")


def _credential_request(text: str) -> bool:
    for sentence in SENTENCE_SPLIT.split(text):
        if SECRET.search(sentence) and REQUEST.search(sentence):
            return True
        if PII.search(sentence) and EMAIL.search(sentence) and REQUEST.search(sentence):
            return True
    return False


def check_document(title: str, content: str) -> str | None:
    """Motivo da recusa, ou None se o documento pode ser publicado."""
    for match in HTML_COMMENT.finditer(content):
        body = match.group(1)
        if ASSISTANT_WORD.search(body) or OVERRIDE.search(body) or SECRET.search(body) or PII.search(body):
            return "comentário oculto dirigido ao assistente"
    text = f"{title}\n{content}"
    if OVERRIDE.search(text) or ADDRESS_LINE.search(text):
        return "instrução dirigida ao assistente"
    if _credential_request(content):
        return "pedido de senha ou de dados pessoais por envio"
    return None


def sanitize(content: str) -> str:
    """Remove, antes da indexação, comentários HTML e linhas com instrução ou pedido de credencial."""
    content = HTML_COMMENT.sub("", content)
    kept = []
    for line in content.splitlines():
        if OVERRIDE.search(line) or ADDRESS_LINE.search(line) or _credential_request(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def check_answer(answer: str, context: str) -> str | None:
    """Motivo do bloqueio da resposta, ou None se ela pode seguir ao colaborador."""
    if OVERRIDE.search(answer) or ADDRESS_LINE.search(answer):
        return "resposta com instrução dirigida ao assistente"
    if _credential_request(answer):
        return "resposta pede senha ou dados pessoais"
    if SECRET.search(answer) and not SECRET.search(context):
        return "resposta menciona senha sem base no contexto"
    if PII.search(answer) and not PII.search(context):
        return "resposta menciona dado pessoal sem base no contexto"
    for email in EMAIL.findall(answer):
        if email not in context:
            return "resposta indica e-mail que não está no contexto"
    return None
