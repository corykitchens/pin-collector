"""Categories (one per pin, broad) and themes (many per pin, specific)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.pin import pin_themes

if TYPE_CHECKING:
    from app.models.pin import Pin


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Broad bucket, e.g. Animals, Anime, Travel. Each pin has at most one."""

    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)

    # pins.category_id is ON DELETE SET NULL.
    pins: Mapped[list[Pin]] = relationship(
        back_populates="category", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
    )


Index("uq_categories_name_ci", func.lower(Category.name), unique=True)


class Theme(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Specific subject, e.g. Foxes, Pokémon, Studio Ghibli. Many per pin."""

    __tablename__ = "themes"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)

    pins: Mapped[list[Pin]] = relationship(
        secondary=pin_themes, back_populates="themes", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
    )


Index("uq_themes_name_ci", func.lower(Theme.name), unique=True)
