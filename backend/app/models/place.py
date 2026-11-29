"""Acquisition locations and events."""

from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.pin import Pin


class Location(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A reusable geographic place: venue, shop, city, market.

    Fill city/country even for venues so "by country" reporting works.
    `country` is free text; the UI defaults it to "United States" and
    autocompletes from countries already in use.
    """

    __tablename__ = "locations"

    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    region: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)

    # events.location_id and pins.acquisition_location_id are ON DELETE SET NULL.
    events: Mapped[list[Event]] = relationship(
        back_populates="location", passive_deletes=True
    )
    pins: Mapped[list[Pin]] = relationship(
        back_populates="acquisition_location", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
    )


Index(
    "ix_locations_name_trgm",
    Location.name,
    postgresql_using="gin",
    postgresql_ops={"name": "gin_trgm_ops"},
)
Index("ix_locations_country", Location.country)


class Event(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Convention, festival, market. Convention: include the year in the
    name (e.g. "Sakura-Con 2026")."""

    __tablename__ = "events"

    name: Mapped[str] = mapped_column(String(200))
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    description: Mapped[str | None] = mapped_column(Text)

    location: Mapped[Location | None] = relationship(back_populates="events")
    pins: Mapped[list[Pin]] = relationship(
        back_populates="event", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint(
            "end_date IS NULL OR (start_date IS NOT NULL AND end_date >= start_date)",
            name="valid_date_range",
        ),
    )


Index("ix_events_start_date", Event.start_date.desc())
Index(
    "ix_events_name_trgm",
    Event.name,
    postgresql_using="gin",
    postgresql_ops={"name": "gin_trgm_ops"},
)
