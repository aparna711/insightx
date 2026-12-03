"""Authentication endpoints for signup, login, and current-user branch scope."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.auth import (
    AuthMeResponse,
    AuthTokenResponse,
    LoginRequest,
    SignupRequest,
)
from app.services import auth_service
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(
    payload: SignupRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Register a user (first user defaults to admin if role is omitted) and return JWT."""
    return auth_service.signup_user(db=db, payload=payload)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate email & password and return JWT + user profile."""
    return auth_service.authenticate_user(db=db, payload=payload)


@router.get("/me", response_model=AuthMeResponse)
def read_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    """Return the authenticated user's profile and effective branch access scope."""
    return auth_service.get_auth_me(db=db, current_user=current_user)
