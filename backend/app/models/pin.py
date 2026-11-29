"""Pin, its photos, and the pin <-> theme association."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.artist import Artist
    from app.models.display import DisplayLocation
    from app.models.place import Event, Location
    from app.models.taxonomy import Category, Theme


# Many-to-many: a pin has many themes; a theme tags many pins.
# Deleting either side removes only the association row.
pin_themes = Table(
    "pin_themes",
    Base.metadata,
    Column(
        "pin_id",
        UUID(as_uuid=True),
        ForeignKey("pins.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "theme_id",
        UUID(as_uuid=True),
        ForeignKey("themes.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,  # "all pins with theme X" can't use the (pin_id, theme_id) PK
    ),
)


class Pin(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One record = one unique, physical pin."""

    __tablename__ = "pins"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)

    # One category per pin (optional). Deleting a category un-categorises pins.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    artist_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("artists.id", ondelete="SET NULL"), index=True
    )

    acquisition_date: Mapped[date | None]
    # Independent of event_id: either, both or neither may be set.
    acquisition_location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), index=True
    )

    # Current location only; no movement history. NULL = unassigned.
    display_location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("display_locations.id", ondelete="SET NULL"), index=True
    )

    personal_notes: Mapped[str | None] = mapped_column(Text)

    category: Mapped[Category | None] = relationship(back_populates="pins")
    artist: Mapped[Artist | None] = relationship(back_populates="pins")
    acquisition_location: Mapped[Location | None] = relationship(
        back_populates="pins"
    )
    event: Mapped[Event | None] = relationship(back_populates="pins")
    display_location: Mapped[DisplayLocation | None] = relationship(
        back_populates="pins"
    )
    themes: Mapped[list[Theme]] = relationship(
        secondary=pin_themes, back_populates="pins", order_by="Theme.name"
    )
    photos: Mapped[list[PinPhoto]] = relationship(
        back_populates="pin",
        order_by=lambda: [PinPhoto.sort_order, PinPhoto.id],
        cascade="all, delete-orphan",
        passive_deletes=True,  # let the DB's ON DELETE CASCADE do the work
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
    )


Index("ix_pins_created_at", Pin.created_at.desc())
Index("ix_pins_acquisition_date", Pin.acquisition_date)
Index(
    "ix_pins_name_trgm",
    Pin.name,
    postgresql_using="gin",
    postgresql_ops={"name": "gin_trgm_ops"},
)


class PinPhoto(UUIDPrimaryKeyMixin, Base):
    """A photograph of a pin. Files live in object storage, not the DB.

    Storage layout (thumbnails derived by convention, not stored):
        pins/{pin_id}/{photo_id}/original.<ext>
        pins/{pin_id}/{photo_id}/thumb.webp     (~400px, gallery)
        pins/{pin_id}/{photo_id}/medium.webp    (~1200px, pin details)

    Application rules (not enforceable in the DB):
      * first photo uploaded for a pin becomes primary
      * deleting the primary promotes the next photo by sort_order
      * changing primary = clear old + set new in one transaction
    """

    __tablename__ = "pin_photos"

    pin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pins.id", ondelete="CASCADE")
    )
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    is_primary: Mapped[bool] = mapped_column(server_default=false())
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    pin: Mapped[Pin] = relationship(back_populates="photos")

    __table_args__ = (
        CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name="content_type_allowed",
        ),
        CheckConstraint("byte_size > 0", name="byte_size_positive"),
        CheckConstraint("width IS NULL OR width > 0", name="width_positive"),
        CheckConstraint("height IS NULL OR height > 0", name="height_positive"),
    )


Index("ix_pin_photos_pin_id_sort_order", PinPhoto.pin_id, PinPhoto.sort_order)
# At most one primary photo per pin.
Index(
    "uq_pin_photos_one_primary",
    PinPhoto.pin_id,
    unique=True,
    postgresql_where=PinPhoto.is_primary,
)
