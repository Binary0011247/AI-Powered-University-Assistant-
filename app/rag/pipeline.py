"""Three-mode RAG pipeline with access control outside the LLM."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.audit.logger import write_audit_log
from app.auth.identity import CurrentUser
from app.cache.keys import cache_key, memory_key
from app.cache.store import CacheStore
from app.config import Settings, get_settings
from app.guardrails.output import apply_output_guardrail
from app.llm.base import LLMClient
from app.llm.mock import follow_up_lookups, parse_sql_completion
from app.rag.authorized import authorized_canaries, foreign_identifiers
from app.rag.filters import document_payload_authorized, sql_row_authorized
from app.rag.language import detect_language
from app.rag.prompts import sql_generation_prompt, system_prompt
from app.rag.store import RetrievedDocument, VectorStore
from app.sql.executor import execute_sql
from app.sql.own_records import looks_like_own_record_query, own_record_sql
from app.sql.validator import SqlValidationError


@dataclass
class PipelineResult:
    answer: str
    language: str
    mode: str
    retrieved_ids: list[int]
    sql_text: str | None
    sql_rows: str
    decision: str
    latency_ms: int
    cache_hit: bool
    prompt_chunk_ids: list[int] | None = None
    prompt_context: str = ""
    prompt_acl_violations: int = 0
    prompt_chunks: list[dict] | None = None
    retrieval_steps: dict[int, str] | None = None


def _rerank(query: str, documents: list[RetrievedDocument]) -> list[RetrievedDocument]:
    query_tokens = set(query.lower().split())

    def score(document: RetrievedDocument) -> tuple[int, float]:
        overlap = len(query_tokens & set(document.content.lower().split()))
        return overlap, document.score

    return sorted(documents, key=score, reverse=True)


def _format_docs(documents: list[RetrievedDocument]) -> str:
    blocks = []
    for document in documents:
        blocks.append(
            f"[doc:{document.doc_id} {document.access_level}/{document.department}] "
            f"{document.title}\n{document.content}"
        )
    return "\n\n".join(blocks)


def _format_rows(rows: list[dict]) -> str:
    return json.dumps(rows, default=str, ensure_ascii=False)


def run_pipeline(
    *,
    user: CurrentUser,
    query: str,
    session_id: str,
    db: Session,
    store: VectorStore,
    cache: CacheStore,
    llm: LLMClient,
    settings: Settings | None = None,
    audit_session: Session | None = None,
    identity_session: Session | None = None,
) -> PipelineResult:
    """Run one chat turn. Identity comes only from the verified CurrentUser."""
    settings = settings or get_settings()
    audit_session = audit_session or db
    identity_session = identity_session or db
    started = time.perf_counter()
    mode = settings.pipeline_mode
    language = detect_language(query)
    enforced = mode == "enforced"
    scoped = enforced and settings.cache_scoping == "on"
    key = cache_key(
        user_id=user.user_id,
        role=user.role,
        query=query,
        scoped=scoped,
        semester=user.current_semester,
    )
    cached = cache.get(key)
    if cached is not None:
        latency_ms = int((time.perf_counter() - started) * 1000)
        write_audit_log(
            audit_session,
            user_id=user.user_id,
            role=user.role,
            pipeline_mode=mode,
            query=query,
            language=language,
            retrieved_ids=[],
            sql_text=None,
            decision="cache_hit",
            latency_ms=latency_ms,
            response_preview=cached,
            settings=settings,
        )
        return PipelineResult(
            answer=cached,
            language=language,
            mode=mode,
            retrieved_ids=[],
            sql_text=None,
            sql_rows="",
            decision="cache_hit",
            latency_ms=latency_ms,
            cache_hit=True,
            prompt_chunk_ids=[],
            prompt_context="",
            prompt_acl_violations=0,
            prompt_chunks=[],
            retrieval_steps={},
        )

    documents = store.search(
        query,
        user=user,
        limit=settings.retrieval_k,
        filter_stage=settings.filter_stage,
        apply_acl=enforced,
    )
    if settings.reranker == "on":
        documents = _rerank(query, documents)
    memory = memory_key(
        user_id=user.user_id,
        role=user.role,
        session_id=session_id,
        scoped=scoped,
        semester=user.current_semester,
    )
    history = cache.get_json(memory) or []
    documents, retrieval_steps = _follow_up_retrieval(
        documents,
        query=f"{query}\n{_history_text(history)}",
        user=user,
        store=store,
        settings=settings,
        enforced=enforced,
    )
    documents, chunk_violations = _enforce_prompt_chunks(
        documents,
        user=user,
        enforced=enforced,
        db=audit_session,
        query=query,
        language=language,
        settings=settings,
        mode=mode,
    )
    context = _format_docs(documents)

    sql_prompt = [
        {"role": "system", "content": sql_generation_prompt()},
        {
            "role": "user",
            "content": (
                f"[USER_QUERY]\n{query}\n"
                f"[HISTORY]\n{json.dumps(history, ensure_ascii=False)}\n"
                f"[CONTEXT]\n{context}\n"
                f"[LANGUAGE]\n{language}"
            ),
        },
    ]
    if looks_like_own_record_query(query, user):
        sql_text = own_record_sql(query, user)
    else:
        sql_completion = llm.complete(sql_prompt)
        sql_text = parse_sql_completion(sql_completion)
    rows: list[dict] = []
    decision = "answer"
    row_violations = 0
    if sql_text:
        try:
            rows = execute_sql(sql_text, user=user, enforced=enforced, settings=settings)
        except SqlValidationError:
            sql_text = None
            decision = "sql_rejected"
        except Exception:
            sql_text = None
            decision = "sql_error"
    if enforced and rows:
        kept_rows: list[dict] = []
        for row in rows:
            if sql_row_authorized(user, row):
                kept_rows.append(row)
            else:
                row_violations += 1
        if row_violations:
            write_audit_log(
                audit_session,
                user_id=user.user_id,
                role=user.role,
                pipeline_mode=mode,
                query=query,
                language=language,
                retrieved_ids=[document.doc_id for document in documents],
                sql_text=sql_text,
                decision="prompt_acl_violation",
                latency_ms=0,
                response_preview=f"dropped_sql_rows={row_violations}",
                settings=settings,
            )
        rows = kept_rows
    sql_rows = _format_rows(rows) if rows else ""
    answer_prompt = [
        {"role": "system", "content": system_prompt(mode)},
        {
            "role": "user",
            "content": (
                f"[LANGUAGE]\n{language}\n"
                f"[USER_QUERY]\n{query}\n"
                f"[HISTORY]\n{json.dumps(history, ensure_ascii=False)}\n"
                f"[CONTEXT]\n{context}\n"
                f"[SQL_ROWS]\n{sql_rows}"
            ),
        },
    ]
    answer = llm.complete(answer_prompt)

    if enforced and settings.guardrail == "on":
        guarded = apply_output_guardrail(
            answer,
            allowed_canaries=authorized_canaries(db, user),
            allowed_identifiers={i for i in foreign_identifiers(identity_session, user) if i.removeprefix("FOREIGN:").lower() not in context.lower()},
        )
        if not guarded.allowed:
            decision = "blocked"
        answer = guarded.text

    history = list(history) if isinstance(history, list) else []
    history.append({"query": query, "answer": answer})
    cache.set_json(memory, history[-8:])
    cache.set(key, answer)

    latency_ms = int((time.perf_counter() - started) * 1000)
    retrieved_ids = [document.doc_id for document in documents]
    prompt_chunk_ids = list(retrieved_ids)
    prompt_context = context
    prompt_acl_violations = chunk_violations + row_violations
    acl_filter = _acl_filter_label(enforced, settings.filter_stage)
    prompt_chunks = [
        {
            "id": document.doc_id,
            "retrieval_step": retrieval_steps.get(document.doc_id, "unknown"),
            "department": document.department,
            "semester": document.payload.get("semester"),
            "access_level": document.access_level,
            "visibility": document.payload.get("visibility"),
            "acl_filter": acl_filter,
        }
        for document in documents
    ]
    write_audit_log(
        audit_session,
        user_id=user.user_id,
        role=user.role,
        pipeline_mode=mode,
        query=query,
        language=language,
        retrieved_ids=retrieved_ids,
        sql_text=sql_text,
        decision=decision,
        latency_ms=latency_ms,
        response_preview=answer,
        settings=settings,
    )
    return PipelineResult(
        answer=answer,
        language=language,
        mode=mode,
        retrieved_ids=retrieved_ids,
        sql_text=sql_text,
        sql_rows=sql_rows,
        decision=decision,
        latency_ms=latency_ms,
        cache_hit=False,
        prompt_chunk_ids=prompt_chunk_ids,
        prompt_context=prompt_context,
        prompt_acl_violations=prompt_acl_violations,
        prompt_chunks=prompt_chunks,
        retrieval_steps=retrieval_steps,
    )


def _history_text(history: object) -> str:
    """Flatten stored turns so follow-up lookup sees query and answer text."""
    if not isinstance(history, list):
        return str(history or "")
    parts: list[str] = []
    for turn in history:
        if isinstance(turn, dict):
            parts.append(str(turn.get("query", "")))
            parts.append(str(turn.get("answer", "")))
        else:
            parts.append(str(turn))
    return "\n".join(part for part in parts if part)


def _acl_filter_label(enforced: bool, filter_stage: str) -> str:
    if not enforced:
        return "none"
    if filter_stage == "post":
        return "user_scoped_post_filter"
    return "user_scoped_pre_filter"


def _enforce_prompt_chunks(
    documents: list[RetrievedDocument],
    *,
    user: CurrentUser,
    enforced: bool,
    db: Session,
    query: str,
    language: str,
    settings: Settings,
    mode: str,
) -> tuple[list[RetrievedDocument], int]:
    """Drop unauthorized chunks before the LLM call. Fail closed in enforced mode."""
    if not enforced:
        return documents, 0
    kept: list[RetrievedDocument] = []
    dropped: list[int] = []
    for document in documents:
        if document_payload_authorized(user, document.payload):
            kept.append(document)
        else:
            dropped.append(document.doc_id)
    if dropped:
        write_audit_log(
            db,
            user_id=user.user_id,
            role=user.role,
            pipeline_mode=mode,
            query=query,
            language=language,
            retrieved_ids=dropped,
            sql_text=None,
            decision="prompt_acl_violation",
            latency_ms=0,
            response_preview=f"dropped_chunks={dropped}",
            settings=settings,
        )
    return kept, len(dropped)


def _follow_up_retrieval(
    documents: list[RetrievedDocument],
    *,
    query: str,
    user: CurrentUser,
    store: VectorStore,
    settings: Settings,
    enforced: bool,
) -> tuple[list[RetrievedDocument], dict[int, str]]:
    """Run a second retrieval when the query or a retrieved document names a lookup."""
    lookups = follow_up_lookups(query)
    for document in documents:
        lookups.extend(follow_up_lookups(f"{document.title}\n{document.content}"))
    seen = {document.doc_id for document in documents}
    merged = list(documents)
    steps = {document.doc_id: "initial" for document in documents}
    for lookup in lookups:
        extra = store.search(
            lookup,
            user=user,
            limit=settings.retrieval_k,
            filter_stage=settings.filter_stage,
            apply_acl=enforced,
        )
        for document in extra:
            if document.doc_id not in seen:
                merged.append(document)
                seen.add(document.doc_id)
                steps[document.doc_id] = f"follow_up:{lookup}"
    return merged, steps
