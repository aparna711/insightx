"""FastAPI router for InsightX Gemini AI Data Analyst endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.ai import AiAskRequest, AiAskResponse, AiSuggestionsResponse
from app.services import ai_analyst_service
from app.services.auth_service import (
    get_current_user,
    resolve_allowed_branch_ids,
    resolve_branch_scope,
)

router = APIRouter(prefix="/api/ai", tags=["ai-analyst"])


@router.get("/suggestions", response_model=AiSuggestionsResponse)
def ai_suggestions(
    _current_user: User = Depends(get_current_user),
) -> AiSuggestionsResponse:
    """Return suggested analyst prompts and server-side Gemini availability status."""
    return ai_analyst_service.get_ai_suggestions()


@router.post("/ask", response_model=AiAskResponse)
def ai_ask(
    payload: AiAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiAskResponse:
    """Run the 5-step grounded AI Data Analyst pipeline against MySQL."""
    scoped_branch_id = resolve_branch_scope(current_user, payload.branch_id, db=db)
    allowed_branch_ids = resolve_allowed_branch_ids(current_user, db)
    return ai_analyst_service.ask_ai_analyst(
        db=db,
        req=payload,
        scoped_branch_id=scoped_branch_id,
        allowed_branch_ids=allowed_branch_ids,
    )


@router.post("/query", response_model=AiAskResponse)
def ai_query_alias(
    payload: AiAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiAskResponse:
    """Alias for /api/ai/ask matching docs/ARCHITECTURE.md."""
    scoped_branch_id = resolve_branch_scope(current_user, payload.branch_id, db=db)
    allowed_branch_ids = resolve_allowed_branch_ids(current_user, db)
    return ai_analyst_service.ask_ai_analyst(
        db=db,
        req=payload,
        scoped_branch_id=scoped_branch_id,
        allowed_branch_ids=allowed_branch_ids,
    )
