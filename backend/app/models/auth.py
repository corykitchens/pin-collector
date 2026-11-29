"""Shared-account authentication with server-managed sessions."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CHAR, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The single shared login. Created via CLI/seed script; no sign-up.
    password_hash is Argon2id (pwdlib / argon2-cffi)."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))

    sessions: Mapped[list[UserSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


Index("uq_users_email_ci", func.lower(User.email), unique=True)


class UserSession(UUIDPrimaryKeyMixin, Base):
    """One row per logged-in device. (Named UserSession to avoid clashing
    with sqlalchemy.orm.Session.)

    The cookie (HttpOnly, Secure, SameSite=Lax) carries a random token;
    only its SHA-256 hex digest is stored. Sliding expiry (e.g. 30 days).
    Changing the password deletes all other sessions.
    """

    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship(back_populates="sessions")


Index("ix_sessions_expires_at", UserSession.expires_at)
