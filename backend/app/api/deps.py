"""Shared dependencies: database session, CSRF protection, signed-in session."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import APIError
from app.core.security import hash_token
from app.db.session import get_db
from app.models import UserSession

DB = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "pin-collector"


def utcnow() -> datetime:
    return datetime.now(UTC)


def csrf_protect(request: Request, settings: SettingsDep) -> None:
    """State-changing requests need the custom header and (if sent) a matching Origin."""
    if request.method in SAFE_METHODS:
        return
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise APIError(403, "csrf_failed", "Missing X-Requested-With header")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != settings.public_origin:
        raise APIError(403, "csrf_failed", "Request origin not allowed")


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def require_session(
    request: Request, response: Response, db: DB, settings: SettingsDep
) -> UserSession:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise APIError(401, "not_authenticated", "Not signed in")
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    now = utcnow()
    if session is None or session.expires_at <= now:
        raise APIError(401, "not_authenticated", "Session expired, please sign in again")

    # Sliding expiry, written at most once per `session_touch_minutes`.
    if now - session.last_seen_at > timedelta(minutes=settings.session_touch_minutes):
        session.last_seen_at = now
        session.expires_at = now + timedelta(days=settings.session_days)
        db.commit()
        set_session_cookie(response, token, settings)  # refresh the browser's expiry too
    return session


CurrentSession = Annotated[UserSession, Depends(require_session)]
