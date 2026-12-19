"""Cache de respostas: exato (chave pela empresa, versão do índice e pergunta) e semântico (pgvector).

A chave tem a empresa (INC-01) e a versão do índice da empresa (INC-03): quando um documento é publicado
ou removido, a versão muda e nenhuma resposta antiga é servida. Perguntas pessoais não entram no cache
(INC-02); ver docs/adr/0001-chave-e-politica-do-cache.md.
"""

import hashlib
import re

from psycopg.types.json import Jsonb

from . import config, db


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(tenant_id: str, index_version: str, question: str) -> str:
    raw = f"{tenant_id}\n{index_version}\n{normalize(question)}"
    return hashlib.sha256(raw.encode()).hexdigest()


def get_exact(tenant_id: str, index_version: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(tenant_id, index_version, question),)).fetchone()
    return row[0] if row else None


def put_exact(tenant_id: str, index_version: str, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, index_version, question, response) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(tenant_id, index_version, question), tenant_id, index_version, question, Jsonb(response)),
        )


def get_semantic(tenant_id: str, index_version: str, embedding: list[float]) -> tuple[dict, float] | None:
    vector = db.vector_literal(embedding)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE tenant_id = %s AND index_version = %s "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
            (vector, tenant_id, index_version, vector),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(tenant_id: str, index_version: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, index_version, question, embedding, response) "
            "VALUES (%s, %s, %s, %s::vector, %s)",
            (tenant_id, index_version, question, db.vector_literal(embedding), Jsonb(response)))
