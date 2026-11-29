"""Artists (creator / maker / brand) and their links."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.pin import Pin


class Artist(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "artists"

    name: Mapped[str] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)
    # Image stored at artists/{id}/... ; key kept here.
    profile_image_key: Mapped[str | None] = mapped_column(String(500))
    personal_notes: Mapped[str | None] = mapped_column(Text)

    links: Mapped[list[ArtistLink]] = relationship(
        back_populates="artist",
        order_by=lambda: [ArtistLink.sort_order, ArtistLink.id],
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # pins.artist_id is ON DELETE SET NULL; let the DB handle it.
    pins: Mapped[list[Pin]] = relationship(
        back_populates="artist", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
    )


# Case-insensitive uniqueness: "Mika Studio" == "mika studio".
Index("uq_artists_name_ci", func.lower(Artist.name), unique=True)
Index(
    "ix_artists_name_trgm",
    Artist.name,
    postgresql_using="gin",
    postgresql_ops={"name": "gin_trgm_ops"},
)


class ArtistLink(UUIDPrimaryKeyMixin, Base):
    """Website / Instagram / Etsy / etc. `label` is free text; the UI
    suggests common platforms. URL scheme is validated in Pydantic."""

    __tablename__ = "artist_links"

    artist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artists.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(String(50))
    url: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))

    artist: Mapped[Artist] = relationship(back_populates="links")

    __table_args__ = (
        UniqueConstraint("artist_id", "url", name="uq_artist_links_artist_id_url"),
        CheckConstraint("btrim(label) <> ''", name="label_not_blank"),
    )


Index(
    "ix_artist_links_artist_id_sort_order",
    ArtistLink.artist_id,
    ArtistLink.sort_order,
)
