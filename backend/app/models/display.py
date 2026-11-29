"""Physical display / storage locations (banners, boards, binders...)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.pin import Pin


class DisplayLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """`type` is flexible free text. The API trims and normalises
    capitalisation; the UI autocompletes from a starter list plus
    SELECT DISTINCT type."""

    __tablename__ = "display_locations"

    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(50))
    room: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    # Image stored at displays/{id}/... ; key kept here.
    photo_key: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))

    # pins.display_location_id is ON DELETE SET NULL -> pins become unassigned.
    pins: Mapped[list[Pin]] = relationship(
        back_populates="display_location", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("btrim(type) <> ''", name="type_not_blank"),
    )


Index("uq_display_locations_name_ci", func.lower(DisplayLocation.name), unique=True)
