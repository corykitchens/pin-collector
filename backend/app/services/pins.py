"""Gallery query building and pin reference validation."""

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import APIError
from app.models import (
    Artist,
    Category,
    DisplayLocation,
    Event,
    Location,
    Pin,
    PinPhoto,
    Theme,
    pin_themes,
)
from app.schemas.pins import PinFilters, PinSort


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def filter_conditions(f: PinFilters) -> list:
    conds: list = []
    if f.category_id:
        conds.append(Pin.category_id.in_(f.category_id))
    if f.artist_id:
        conds.append(Pin.artist_id.in_(f.artist_id))
    if f.event_id:
        conds.append(Pin.event_id.in_(f.event_id))
    if f.display_id:
        conds.append(Pin.display_location_id.in_(f.display_id))
    if f.location_id:
        # The pin's own location, or its event's location when the pin has none.
        via_event = select(Event.id).where(Event.location_id.in_(f.location_id))
        conds.append(
            or_(
                Pin.acquisition_location_id.in_(f.location_id),
                and_(Pin.acquisition_location_id.is_(None), Pin.event_id.in_(via_event)),
            )
        )
    if f.theme_id:
        if f.theme_match == "all":
            having_all = (
                select(pin_themes.c.pin_id)
                .where(pin_themes.c.theme_id.in_(f.theme_id))
                .group_by(pin_themes.c.pin_id)
                .having(func.count(func.distinct(pin_themes.c.theme_id)) == len(set(f.theme_id)))
            )
            conds.append(Pin.id.in_(having_all))
        else:
            conds.append(Pin.id.in_(select(pin_themes.c.pin_id).where(pin_themes.c.theme_id.in_(f.theme_id))))
    if f.unassigned:
        conds.append(Pin.display_location_id.is_(None))
    if f.no_artist:
        conds.append(Pin.artist_id.is_(None))
    if f.no_category:
        conds.append(Pin.category_id.is_(None))
    if f.needs_photo:
        conds.append(~exists().where(PinPhoto.pin_id == Pin.id))
    if f.q:
        for token in f.q.split():
            p = _like(token)
            conds.append(
                or_(
                    Pin.name.ilike(p, escape="\\"),
                    Pin.artist.has(Artist.name.ilike(p, escape="\\")),
                    Pin.category.has(Category.name.ilike(p, escape="\\")),
                    Pin.themes.any(Theme.name.ilike(p, escape="\\")),
                    Pin.acquisition_location.has(
                        or_(Location.name.ilike(p, escape="\\"), Location.city.ilike(p, escape="\\"))
                    ),
                    Pin.event.has(Event.name.ilike(p, escape="\\")),
                )
            )
    return conds


def _apply_sort(stmt: Select, f: PinFilters) -> Select:
    sort = f.sort or (PinSort.relevance if f.q else PinSort.recent)
    if sort == PinSort.relevance and not f.q:
        sort = PinSort.recent
    match sort:
        case PinSort.acquired:
            return stmt.order_by(Pin.acquisition_date.desc().nulls_last(), Pin.created_at.desc(), Pin.id)
        case PinSort.name:
            return stmt.order_by(func.lower(Pin.name), Pin.id)
        case PinSort.artist:
            return stmt.outerjoin(Artist, Pin.artist_id == Artist.id).order_by(
                func.lower(Artist.name).asc().nulls_last(), func.lower(Pin.name), Pin.id
            )
        case PinSort.category:
            return stmt.outerjoin(Category, Pin.category_id == Category.id).order_by(
                func.lower(Category.name).asc().nulls_last(), func.lower(Pin.name), Pin.id
            )
        case PinSort.relevance:
            return stmt.order_by(
                func.word_similarity(f.q, Pin.name).desc(), Pin.created_at.desc(), Pin.id
            )
        case _:
            return stmt.order_by(Pin.created_at.desc(), Pin.id)


SUMMARY_LOAD = (
    joinedload(Pin.artist),
    joinedload(Pin.category),
    selectinload(Pin.themes),
    selectinload(Pin.photos),
)

DETAIL_LOAD = (
    *SUMMARY_LOAD,
    joinedload(Pin.acquisition_location),
    joinedload(Pin.event).joinedload(Event.location),
    joinedload(Pin.display_location),
)


def search_pins(db: Session, f: PinFilters) -> tuple[Sequence[Pin], int]:
    conds = filter_conditions(f)
    total = db.scalar(select(func.count()).select_from(Pin).where(*conds)) or 0
    stmt = _apply_sort(select(Pin).where(*conds), f)
    stmt = stmt.options(*SUMMARY_LOAD).limit(f.page_size).offset((f.page - 1) * f.page_size)
    pins = db.scalars(stmt).unique().all()
    return pins, total


def get_pin(db: Session, pin_id: uuid.UUID) -> Pin | None:
    return db.scalars(select(Pin).where(Pin.id == pin_id).options(*DETAIL_LOAD)).unique().one_or_none()


# ---------- reference validation ----------

REFS = {
    "category_id": (Category, "Category"),
    "artist_id": (Artist, "Artist"),
    "acquisition_location_id": (Location, "Location"),
    "event_id": (Event, "Event"),
    "display_location_id": (DisplayLocation, "Display location"),
}


def check_refs(db: Session, values: dict) -> None:
    """422 naming the field if any referenced id doesn't exist."""
    fields: dict[str, str] = {}
    for field, (model, label) in REFS.items():
        ref_id = values.get(field)
        if ref_id is not None and db.get(model, ref_id) is None:
            fields[field] = f"{label} not found"
    if fields:
        raise APIError(422, "validation_error", next(iter(fields.values())), fields=fields)


def load_themes(db: Session, theme_ids: list[uuid.UUID]) -> list[Theme]:
    unique = list(dict.fromkeys(theme_ids))
    if not unique:
        return []
    themes = db.scalars(select(Theme).where(Theme.id.in_(unique))).all()
    if len(themes) != len(unique):
        raise APIError(422, "validation_error", "Theme not found", fields={"theme_ids": "One or more themes not found"})
    return list(themes)


def similar_pins(db: Session, name: str, exclude_id: uuid.UUID | None, limit: int = 5) -> Sequence[Pin]:
    score = func.similarity(Pin.name, name)
    stmt = select(Pin).where(score >= 0.3)
    if exclude_id:
        stmt = stmt.where(Pin.id != exclude_id)
    stmt = stmt.order_by(score.desc()).limit(limit).options(*SUMMARY_LOAD)
    return db.scalars(stmt).unique().all()
