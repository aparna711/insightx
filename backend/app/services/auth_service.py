"""Authentication, password hashing, JWT verification, and branch-level RBAC."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Branch, User
from app.schemas.auth import (
    AuthMeResponse,
    AuthTokenResponse,
    BranchAccessScope,
    LoginRequest,
    SignupRequest,
    UserProfile,
)

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a fresh salt."""
    raw_bytes = password.encode("utf-8")
    if len(raw_bytes) > 72:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be 72 bytes or fewer.",
        )
    return bcrypt.hashpw(raw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    """Create a signed HS256 JWT access token embedding user identity and role."""
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": user.user_id,
        "email": user.email,
        "role": user.role,
        "branch_id": user.assigned_branch_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify and decode a JWT access token or raise HTTP 401."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not isinstance(payload, dict) or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token payload is missing subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency returning the active authenticated User from Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id = str(payload["sub"])
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account for this token no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    return user


def resolve_branch_scope(
    current_user: User,
    requested_branch_id: str | None = None,
    db: Session | None = None,
) -> str | None:
    """Enforce branch-level access control for the current user.

    - admin & analyst: can view all branches (None) or filter by any branch_id.
    - branch_manager: strictly locked to current_user.assigned_branch_id; any query
      explicitly targeting a different branch_id is rejected with 403 Forbidden.
    - regional_manager: if assigned_branch_id is set, restricts requested_branch_id
      to branches within that branch's region (rejecting cross-region queries with 403).
    """
    requested = (
        requested_branch_id.strip()
        if requested_branch_id and requested_branch_id.strip()
        else None
    )

    if current_user.role in ("admin", "analyst"):
        return requested

    if current_user.role == "branch_manager":
        if not current_user.assigned_branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Branch manager account has no assigned branch.",
            )
        if requested is not None and requested != current_user.assigned_branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied: branch_manager is restricted to branch "
                    f"'{current_user.assigned_branch_id}' and cannot access '{requested}'."
                ),
            )
        return current_user.assigned_branch_id

    if current_user.role == "regional_manager":
        if not current_user.assigned_branch_id:
            return requested
        if db is None:
            if requested is not None and requested != current_user.assigned_branch_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied for requested branch.",
                )
            return requested or current_user.assigned_branch_id

        assigned_branch = db.get(Branch, current_user.assigned_branch_id)
        if assigned_branch is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned branch for regional manager was not found.",
            )
        if requested is not None:
            target_branch = db.get(Branch, requested)
            if target_branch is None or target_branch.region != assigned_branch.region:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Access denied: regional_manager is restricted to region "
                        f"'{assigned_branch.region}'."
                    ),
                )
            return requested
        return None

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Unsupported role '{current_user.role}'.",
    )


def resolve_allowed_branch_ids(current_user: User, db: Session) -> list[str] | None:
    """Return explicit list of allowed branch_ids for scoped roles, or None for all branches."""
    if current_user.role in ("admin", "analyst"):
        return None
    if current_user.role == "branch_manager":
        if not current_user.assigned_branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Branch manager account has no assigned branch.",
            )
        return [current_user.assigned_branch_id]
    if current_user.role == "regional_manager":
        if not current_user.assigned_branch_id:
            return None
        assigned_branch = db.get(Branch, current_user.assigned_branch_id)
        if assigned_branch is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned branch for regional manager was not found.",
            )
        rows = db.execute(
            select(Branch.branch_id).where(Branch.region == assigned_branch.region)
        ).scalars().all()
        return list(rows)
    return None


def require_write_permission(
    current_user: User,
    *,
    action: Literal["upload", "rollback"],
) -> None:
    """Enforce role permissions for mutating upload/rollback endpoints."""
    if current_user.role == "analyst":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Access denied: 'analyst' role has read-only access and cannot "
                f"perform {action} operations."
            ),
        )


def build_branch_scope(db: Session, user: User) -> BranchAccessScope:
    """Construct the BranchAccessScope metadata for a User."""
    assigned_branch = (
        db.get(Branch, user.assigned_branch_id) if user.assigned_branch_id else None
    )
    is_read_only = user.role == "analyst"

    if user.role in ("admin", "analyst"):
        return BranchAccessScope(
            scope_mode="all",
            assigned_branch_id=user.assigned_branch_id,
            assigned_branch_name=assigned_branch.branch_name if assigned_branch else None,
            assigned_city=assigned_branch.city if assigned_branch else None,
            assigned_region=assigned_branch.region if assigned_branch else None,
            allowed_branch_ids=None,
            can_upload=not is_read_only,
            can_rollback=not is_read_only,
            read_only=is_read_only,
        )

    if user.role == "branch_manager":
        return BranchAccessScope(
            scope_mode="branch",
            assigned_branch_id=user.assigned_branch_id,
            assigned_branch_name=assigned_branch.branch_name if assigned_branch else None,
            assigned_city=assigned_branch.city if assigned_branch else None,
            assigned_region=assigned_branch.region if assigned_branch else None,
            allowed_branch_ids=[user.assigned_branch_id] if user.assigned_branch_id else [],
            can_upload=True,
            can_rollback=True,
            read_only=False,
        )

    # regional_manager
    allowed_ids = resolve_allowed_branch_ids(user, db)
    return BranchAccessScope(
        scope_mode="region" if assigned_branch else "all",
        assigned_branch_id=user.assigned_branch_id,
        assigned_branch_name=assigned_branch.branch_name if assigned_branch else None,
        assigned_city=assigned_branch.city if assigned_branch else None,
        assigned_region=assigned_branch.region if assigned_branch else None,
        allowed_branch_ids=allowed_ids,
        can_upload=True,
        can_rollback=True,
        read_only=False,
    )


def serialize_user_profile(db: Session, user: User) -> UserProfile:
    """Serialize a User ORM instance into a public UserProfile DTO."""
    scope = build_branch_scope(db, user)
    return UserProfile(
        user_id=user.user_id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        assigned_branch_id=user.assigned_branch_id,
        assigned_branch_name=scope.assigned_branch_name,
        is_active=user.is_active,
        created_at=user.created_at,
        branch_scope=scope,
    )


def signup_user(db: Session, payload: SignupRequest) -> AuthTokenResponse:
    """Register a new user, defaulting the first account to admin if role is omitted."""
    existing = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An account with email '{payload.email}' already exists.",
        )

    user_count = int(db.execute(select(func.count(User.user_id))).scalar_one() or 0)
    resolved_role = payload.role if payload.role is not None else (
        "admin" if user_count == 0 else "analyst"
    )

    branch_id = payload.assigned_branch_id
    if resolved_role == "branch_manager" and not branch_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="assigned_branch_id is required when registering a branch_manager.",
        )

    if branch_id is not None:
        branch = db.get(Branch, branch_id)
        if branch is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Assigned branch '{branch_id}' was not found. "
                    "Import or select a valid branch_id."
                ),
            )

    if resolved_role in ("admin", "analyst"):
        branch_id = None

    user = User(
        user_id=str(uuid.uuid4()),
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=resolved_role,
        assigned_branch_id=branch_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    profile = serialize_user_profile(db, user)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


def authenticate_user(db: Session, payload: LoginRequest) -> AuthTokenResponse:
    """Validate email/password credentials and return a signed JWT + user profile."""
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    token = create_access_token(user)
    profile = serialize_user_profile(db, user)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


def get_auth_me(db: Session, current_user: User) -> AuthMeResponse:
    """Return current authenticated user profile and branch access scope."""
    profile = serialize_user_profile(db, current_user)
    return AuthMeResponse(user=profile, branch_scope=profile.branch_scope)
