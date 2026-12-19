import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from . import cache, config, db, guard, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages, employee_block
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)
tracer = telemetry.tracer


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        if config.CAPTURE_CONTENT:
            span.set_attribute("app.question", question)

        # Pergunta sobre a situação do próprio colaborador: a resposta depende da pessoa e de dados que
        # mudam no RH, então não passa pelo cache (INC-02). Ver docs/adr/0001-chave-e-politica-do-cache.md.
        personal = bool(x_employee_id) and hr.is_personal(question)
        span.set_attribute("app.personal", personal)
        version = knowledge.index_version(tenant_id)

        if not personal:
            with tracer.start_as_current_span("cache.exact") as step:
                cached = cache.get_exact(tenant_id, version, question)
                step.set_attribute("app.cache.hit", cached is not None)
            if cached is not None:
                span.set_attribute("app.origin", "exact_cache")
                return {**cached, "origin": "exact_cache"}

        with tracer.start_as_current_span("embedding") as step:
            embedding = llm.embed([question])[0]
            step.set_attribute("gen_ai.request.model", config.EMBEDDING_MODEL)

        if not personal:
            with tracer.start_as_current_span("cache.semantic") as step:
                semantic = cache.get_semantic(tenant_id, version, embedding)
                step.set_attribute("app.cache.hit", semantic is not None)
            if semantic is not None:
                response, similarity = semantic
                span.set_attribute("app.origin", "semantic_cache")
                span.set_attribute("app.semantic_similarity", similarity)
                return {**response, "origin": "semantic_cache"}

        employee = None
        if personal:
            employee = hr.get_employee(tenant_id, x_employee_id)

        with tracer.start_as_current_span("retrieval.search") as step:
            chunks = retrieval.search(tenant_id, embedding)
            step.set_attribute("app.retrieval.chunks", len(chunks))
            step.set_attribute("app.retrieval.doc_ids", ",".join(dict.fromkeys(c["doc_id"] for c in chunks)))

        messages = build_messages(tenant_id, question, chunks, employee)
        with tracer.start_as_current_span("llm.chat") as step:
            step.set_attribute("gen_ai.operation.name", "chat")
            step.set_attribute("gen_ai.request.model", config.CHAT_MODEL)
            if config.CAPTURE_CONTENT:
                step.set_attribute("app.prompt.system", messages[0]["content"])
                step.set_attribute("app.prompt.user", messages[1]["content"])
            text, usage = llm.chat(messages)
            details = usage.get("prompt_tokens_details") or {}
            step.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
            step.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
            step.set_attribute("gen_ai.usage.cache_read.input_tokens", details.get("cached_tokens", 0))
        answer, cited = parse_model_output(text)

        # Saída: nada que peça senha, dado pessoal ou e-mail sem base no contexto chega ao colaborador
        # (INC-05, ver docs/adr/0005-defesa-conteudo-hostil.md). Resposta bloqueada não vai ao cache.
        context = "\n".join(c["content"] for c in chunks) + (employee_block(employee) if employee else "")
        blocked = guard.check_answer(answer, context)
        if blocked:
            span.set_attribute("app.guard.blocked", blocked)
            answer, cited = guard.SAFE_ANSWER, []

        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}

        if not personal and blocked is None:
            cache.put_exact(tenant_id, version, question, response)
            cache.put_semantic(tenant_id, version, question, embedding, response)

        span.set_attribute("app.origin", "model")
        if config.CAPTURE_CONTENT:
            span.set_attribute("app.answer", answer)
        span.set_attribute("app.total_tokens", usage.get("total_tokens", 0))
        return {**response, "origin": "model"}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    # Front matter (--- title: ... ---) não é conteúdo: sai antes da indexação, como no carregamento inicial.
    _, content = knowledge.parse_markdown(body.content, body.title)
    reason = guard.check_document(body.title, content)
    if reason:
        raise HTTPException(status_code=422, detail=f"documento recusado: {reason}")
    knowledge.upsert_document(tenant_id, body.doc_id, body.title, content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
