"""Shared-account login with server-side sessions."""

from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import delete, func, select

from app.api.deps import (
    DB,
    CurrentSession,
    SettingsDep,
    clear_session_cookie,
    csrf_protect,
    set_session_cookie,
    utcnow,
)
from app.core.errors import APIError, not_found
from app.core.security import (
    device_label,
    hash_password,
    hash_token,
    login_limiter,
    new_session_token,
    verify_password,
)
from app.models import User, UserSession
from app.schemas.auth import ChangePasswordIn, LoginIn, MeOut, SessionOut

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(csrf_protect)])


def _create_session(db: DB, user: User, request: Request, settings: SettingsDep) -> str:
    token = new_session_token()
    now = utcnow()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            user_agent=(request.headers.get("user-agent") or "")[:500] or None,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=settings.session_days),
        )
    )
    return token


def purge_expired_sessions(db: DB) -> None:
    db.execute(delete(UserSession).where(UserSession.expires_at <= utcnow()))


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
def login(body: LoginIn, request: Request, response: Response, db: DB, settings: SettingsDep) -> None:
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    keys = (f"ip:{ip}", f"email:{email}")

    if (wait := login_limiter.retry_after(*keys)) is not None:
        raise APIError(
            429, "rate_limited", "Too many failed sign-in attempts. Try again later.", retry_after=wait
        )

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if not verify_password(body.password, user.password_hash if user else None):
        login_limiter.record_failure(*keys)
        raise APIError(401, "invalid_credentials", "Email or password is incorrect")

    login_limiter.reset(*keys)
    purge_expired_sessions(db)
    token = _create_session(db, user, request, settings)  # type: ignore[arg-type]
    db.commit()
    set_session_cookie(response, token, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: CurrentSession, response: Response, db: DB, settings: SettingsDep) -> None:
    db.delete(session)
    db.commit()
    clear_session_cookie(response, settings)


@router.get("/me", response_model=MeOut)
def me(session: CurrentSession, db: DB) -> MeOut:
    user = db.get(User, session.user_id)
    return MeOut(email=user.email)  # type: ignore[union-attr]


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordIn,
    session: CurrentSession,
    request: Request,
    response: Response,
    db: DB,
    settings: SettingsDep,
) -> None:
    user = db.get(User, session.user_id)
    if not verify_password(body.current_password, user.password_hash):  # type: ignore[union-attr]
        raise APIError(
            422, "validation_error", "Current password is incorrect",
            fields={"current_password": "Current password is incorrect"},
        )
    user.password_hash = hash_password(body.new_password)  # type: ignore[union-attr]
    # Sign out every device, then issue a fresh session for this one.
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # type: ignore[union-attr]
    token = _create_session(db, user, request, settings)  # type: ignore[arg-type]
    db.commit()
    set_session_cookie(response, token, settings)


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(session: CurrentSession, db: DB) -> list[SessionOut]:
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == session.user_id, UserSession.expires_at > utcnow())
        .order_by(UserSession.last_seen_at.desc())
    )
    return [
        SessionOut(
            id=s.id,
            device=device_label(s.user_agent),
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            current=s.id == session.id,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: UUID, session: CurrentSession, response: Response, db: DB, settings: SettingsDep
) -> None:
    target = db.get(UserSession, session_id)
    if target is None or target.user_id != session.user_id:
        raise not_found("Session")
    db.delete(target)
    db.commit()
    if target.id == session.id:
        clear_session_cookie(response, settings)
