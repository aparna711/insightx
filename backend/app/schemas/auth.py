"""Pydantic schemas for InsightX authentication and branch-level RBAC."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

RoleLiteral = Literal["admin", "regional_manager", "branch_manager", "analyst"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupRequest(BaseModel):
    """User registration payload for POST /api/auth/signup."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=72)
    role: RoleLiteral | None = None
    assigned_branch_id: str | None = Field(default=None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("assigned_branch_id")
    @classmethod
    def _clean_branch_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LoginRequest(BaseModel):
    """Login credentials payload for POST /api/auth/login."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        return value.strip().lower()


class BranchAccessScope(BaseModel):
    """Effective branch access and permission summary for an authenticated user."""

    scope_mode: Literal["all", "region", "branch"]
    assigned_branch_id: str | None = None
    assigned_branch_name: str | None = None
    assigned_city: str | None = None
    assigned_region: str | None = None
    allowed_branch_ids: list[str] | None = None
    can_upload: bool
    can_rollback: bool
    read_only: bool


class UserProfile(BaseModel):
    """Public user profile returned in auth responses (excludes password_hash)."""

    user_id: str
    full_name: str
    email: str
    role: RoleLiteral
    assigned_branch_id: str | None = None
    assigned_branch_name: str | None = None
    is_active: bool
    created_at: datetime
    branch_scope: BranchAccessScope


class AuthTokenResponse(BaseModel):
    """JWT access token + authenticated user profile."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_minutes: int
    user: UserProfile


class AuthMeResponse(BaseModel):
    """Current authenticated user profile and branch access scope."""

    user: UserProfile
    branch_scope: BranchAccessScope


class BranchDirectoryItem(BaseModel):
    """Lightweight branch metadata for signup/login branch selector."""

    branch_id: str
    branch_name: str
    city: str
    region: str
    store_format: str


class BranchDirectoryResponse(BaseModel):
    """List of available branches for auth and filter selectors."""

    branches: list[BranchDirectoryItem]
