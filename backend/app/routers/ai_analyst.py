"""FastAPI router for InsightX Gemini AI Data Analyst endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.ai import AiAskRequest, AiAskResponse, AiSuggestionsResponse
from app.services import ai_analyst_service

router = APIRouter(prefix="/api/ai", tags=["ai-analyst"])


@router.get("/suggestions", response_model=AiSuggestionsResponse)
def ai_suggestions() -> AiSuggestionsResponse:
    """Return suggested analyst prompts and server-side Gemini availability status."""
    return ai_analyst_service.get_ai_suggestions()


@router.post("/ask", response_model=AiAskResponse)
def ai_ask(
    payload: AiAskRequest,
    db: Session = Depends(get_db),
) -> AiAskResponse:
    """Run the 5-step grounded AI Data Analyst pipeline against MySQL."""
    return ai_analyst_service.ask_ai_analyst(db=db, req=payload)


@router.post("/query", response_model=AiAskResponse)
def ai_query_alias(
    payload: AiAskRequest,
    db: Session = Depends(get_db),
) -> AiAskResponse:
    """Alias for /api/ai/ask matching docs/ARCHITECTURE.md."""
    return ai_analyst_service.ask_ai_analyst(db=db, req=payload)
