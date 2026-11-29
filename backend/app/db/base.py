"""Declarative base, naming convention and shared column mixins."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, MetaData, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Deterministic constraint/index names so Alembic autogenerate produces
# stable, readable migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    type_annotation_map = {
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),  # TIMESTAMPTZ
        date: Date,
    }


class UUIDPrimaryKeyMixin:
    """UUID primary key.

    `default=uuid.uuid4` lets the application know a row's id before it is
    flushed (useful for building storage keys such as pins/{pin_id}/...);
    `gen_random_uuid()` covers rows inserted outside the ORM.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class TimestampMixin:
    """created_at / updated_at.

    Note: `onupdate` only fires for updates made through SQLAlchemy.
    Raw SQL updates will not touch updated_at.
    """

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
