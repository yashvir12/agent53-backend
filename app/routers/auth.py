from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.errors import ApiError
from app.models.session import Session
from app.models.user import User
from app.schemas.auth import AuthSessionResponse, AuthUser, LoginRequest
from app.security import (
    SESSION_COOKIE_NAME,
    create_session,
    get_current_user,
    hash_token,
    login_rate_limiter,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> AuthSessionResponse:
    """Authenticate an IAM user and set an HttpOnly session cookie."""
    account = payload.account.strip()
    username = payload.username.strip()
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{account}:{username}"

    login_rate_limiter.check(rate_key)

    stmt = select(User).where(
        or_(User.account_id == account, User.account_alias == account),
        User.username == username,
    )
    user = db.scalars(stmt).first()

    if user is None or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(rate_key)
        raise ApiError(
            "InvalidCredentials",
            "Your authentication information is incorrect. Please try again.",
            status.HTTP_401_UNAUTHORIZED,
        )

    login_rate_limiter.reset(rate_key)
    raw_token, _session = create_session(
        db=db,
        user=user,
        remember=payload.remember,
        user_agent=request.headers.get("user-agent"),
    )

    max_age = settings.SESSION_TTL_HOURS * 3600 if payload.remember else None
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        path="/",
        secure=settings.COOKIE_SECURE,
        max_age=max_age,
    )

    return AuthSessionResponse(user=AuthUser.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    r53_session: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> None:
    """Invalidate the current session (if any) and clear the session cookie."""
    if r53_session:
        token_digest = hash_token(r53_session)
        db.execute(delete(Session).where(Session.token_hash == token_digest))

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )


@router.get("/session", response_model=AuthSessionResponse)
def get_session(
    current_user: Annotated[User, Depends(get_current_user)],
) -> AuthSessionResponse:
    """Return the currently authenticated user."""
    return AuthSessionResponse(user=AuthUser.model_validate(current_user))
