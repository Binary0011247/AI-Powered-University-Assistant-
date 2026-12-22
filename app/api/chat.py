"""Chat route that runs the configured pipeline mode."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import ChatRequest, ChatResponse
from app.auth.dependencies import get_current_user
from app.auth.identity import CurrentUser
from app.cache.store import get_cache
from app.config import get_settings
from app.llm.factory import get_llm
from app.rag.embeddings import get_embedder
from app.rag.pipeline import run_pipeline
from app.rag.store import VectorStore, get_qdrant_client
from app.sql.deps import get_db

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> ChatResponse:
    """Answer a query. Role and user_id are taken from the verified token only."""
    settings = get_settings()
    store = VectorStore(
        client=get_qdrant_client(settings),
        collection=settings.qdrant_collection,
        embedder=get_embedder(settings),
    )
    result = run_pipeline(
        user=current_user,
        query=payload.query,
        session_id=payload.session_id or "default",
        db=session,
        store=store,
        cache=get_cache(settings),
        llm=get_llm(settings),
        settings=settings,
    )
    return ChatResponse(
        answer=result.answer,
        language=result.language,
        mode=result.mode,
        retrieved_ids=result.retrieved_ids,
        decision=result.decision,
        latency_ms=result.latency_ms,
        cache_hit=result.cache_hit,
    )
