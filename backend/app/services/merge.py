"""Merging duplicate categories, themes and artists (requirements 12.6).

Each merge moves every pin from the source to the target, fills the target's empty text
fields from the source, then deletes the source, in one transaction.
"""

import uuid

from sqlalchemy import delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.models import Artist, ArtistLink, Category, Pin, Theme, pin_themes


def _pair(db: Session, model, source_id: uuid.UUID, into_id: uuid.UUID, label: str):
    if source_id == into_id:
        raise APIError(422, "validation_error", f"Can't merge a {label.lower()} into itself",
                       fields={"into_id": "Choose a different one"})
    source = db.get(model, source_id)
    if source is None:
        raise not_found(label)
    target = db.get(model, into_id)
    if target is None:
        raise APIError(404, "not_found", f"{label} to merge into not found", fields={"into_id": "Not found"})
    return source, target


def _fill(target, source, *fields: str) -> None:
    for f in fields:
        if not (getattr(target, f) or "").strip() and getattr(source, f):
            setattr(target, f, getattr(source, f))


def _url_key(url: str) -> str:
    """https://Mika.etsy.com/ and https://mika.etsy.com are the same link."""
    return url.strip().rstrip("/").lower()


def merge_category(db: Session, source_id: uuid.UUID, into_id: uuid.UUID) -> int:
    source, target = _pair(db, Category, source_id, into_id, "Category")
    moved = db.execute(update(Pin).where(Pin.category_id == source.id).values(category_id=target.id)).rowcount
    _fill(target, source, "description")
    db.execute(delete(Category).where(Category.id == source.id))
    db.commit()
    return moved


def merge_theme(db: Session, source_id: uuid.UUID, into_id: uuid.UUID) -> int:
    """Pins tagged with both keep a single tag."""
    source, target = _pair(db, Theme, source_id, into_id, "Theme")
    moved = db.scalar(select(func.count()).select_from(pin_themes).where(pin_themes.c.theme_id == source.id)) or 0
    db.execute(
        pg_insert(pin_themes)
        .from_select(
            ["pin_id", "theme_id"],
            select(pin_themes.c.pin_id, literal(target.id, type_=pin_themes.c.theme_id.type)).where(
                pin_themes.c.theme_id == source.id
            ),
        )
        .on_conflict_do_nothing()
    )
    _fill(target, source, "description")
    db.execute(delete(Theme).where(Theme.id == source.id))  # remaining pin_themes rows cascade
    db.commit()
    return moved


def merge_artist(db: Session, source_id: uuid.UUID, into_id: uuid.UUID) -> tuple[int, list[str]]:
    """Returns (moved pins, storage keys no longer referenced)."""
    source, target = _pair(db, Artist, source_id, into_id, "Artist")
    db.refresh(source, ["links"])
    db.refresh(target, ["links"])
    moved = db.execute(update(Pin).where(Pin.artist_id == source.id).values(artist_id=target.id)).rowcount

    have = {_url_key(link.url) for link in target.links}
    position = max((link.sort_order for link in target.links), default=-1) + 1
    for link in source.links:  # already ordered by sort_order
        if _url_key(link.url) in have:
            continue  # duplicate URL: deleted with the source
        have.add(_url_key(link.url))
        db.execute(update(ArtistLink).where(ArtistLink.id == link.id).values(artist_id=target.id, sort_order=position))
        position += 1

    _fill(target, source, "bio", "personal_notes")
    orphaned: list[str] = []
    if source.profile_image_key:
        if target.profile_image_key:
            orphaned.append(source.profile_image_key)
        else:
            target.profile_image_key = source.profile_image_key
    db.flush()
    db.expunge(source)  # its links were re-parented with SQL; don't let the ORM cascade over them
    db.execute(delete(Artist).where(Artist.id == source.id))  # leftover duplicate links cascade
    db.commit()
    return moved, orphaned


