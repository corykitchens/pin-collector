"""Import every model so Base.metadata is complete (needed by Alembic)."""

from app.models.pin import Pin, PinPhoto, pin_themes  # noqa: F401  (first: defines pin_themes)
from app.models.artist import Artist, ArtistLink  # noqa: F401
from app.models.taxonomy import Category, Theme  # noqa: F401
from app.models.place import Event, Location  # noqa: F401
from app.models.display import DisplayLocation  # noqa: F401
from app.models.auth import User, UserSession  # noqa: F401

__all__ = [
    "Artist",
    "ArtistLink",
    "Category",
    "DisplayLocation",
    "Event",
    "Location",
    "Pin",
    "PinPhoto",
    "Theme",
    "User",
    "UserSession",
    "pin_themes",
]
