import uuid

from fastapi import APIRouter, status
from sqlalchemy import distinct, func, select

from app.api.deps import DB
from app.core.errors import APIError, invalid_field, not_found
from app.models import DisplayLocation, Pin
from app.schemas.common import UsageOut
from app.schemas.lookups import DisplayCreate, DisplayList, DisplayOrderIn, DisplayOut, DisplayUpdate
from app.services.lookups import apply_changes, ensure_id_free, ensure_name_free
from app.services.storage import media_url

router = APIRouter(prefix="/displays", tags=["displays"])

STARTER_TYPES = ["Banner", "Board", "Binder", "Storage box", "Shadow box", "Ita bag", "Lanyard", "Hat", "Jacket"]
FIELDS = ("name", "type", "room", "description")


def _out(d: DisplayLocation, count: int) -> DisplayOut:
    return DisplayOut(
        id=d.id, name=d.name, type=d.type, room=d.room, description=d.description,
        photo_url=media_url(d.photo_key), sort_order=d.sort_order, pin_count=count,
    )


def _count(db: DB, display_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Pin).where(Pin.display_location_id == display_id)) or 0


def normalise_type(db: DB, value: str) -> str:
    """Reuse an existing spelling that matches apart from capitalisation."""
    value = " ".join(value.split())
    existing = db.scalar(
        select(DisplayLocation.type).where(func.lower(DisplayLocation.type) == value.lower()).limit(1)
    )
    if existing:
        return existing
    starter = next((t for t in STARTER_TYPES if t.lower() == value.lower()), None)
    return starter or value


@router.get("", response_model=DisplayList)
def list_displays(db: DB) -> DisplayList:
    count = func.count(Pin.id)
    rows = db.execute(
        select(DisplayLocation, count)
        .outerjoin(Pin, Pin.display_location_id == DisplayLocation.id)
        .group_by(DisplayLocation.id)
        .order_by(DisplayLocation.sort_order, func.lower(DisplayLocation.name))
    ).all()
    unassigned = db.scalar(select(func.count()).select_from(Pin).where(Pin.display_location_id.is_(None))) or 0
    return DisplayList(items=[_out(d, c) for d, c in rows], unassigned_count=unassigned)


@router.get("/types", response_model=list[str])
def list_types(db: DB) -> list[str]:
    in_use = [t for t in db.scalars(select(distinct(DisplayLocation.type))).all() if t]
    merged = {t.lower(): t for t in STARTER_TYPES}
    merged.update({t.lower(): t for t in in_use})
    return sorted(merged.values(), key=str.lower)


@router.put("/order", response_model=DisplayList)
def reorder(body: DisplayOrderIn, db: DB) -> DisplayList:
    displays = {d.id: d for d in db.scalars(select(DisplayLocation))}
    if len(body.display_ids) != len(set(body.display_ids)) or set(body.display_ids) != set(displays):
        raise invalid_field("display_ids", "Must contain every display exactly once")
    for position, did in enumerate(body.display_ids):
        displays[did].sort_order = position
    db.commit()
    return list_displays(db)


@router.get("/{display_id}", response_model=DisplayOut)
def read_display(display_id: uuid.UUID, db: DB) -> DisplayOut:
    d = db.get(DisplayLocation, display_id)
    if d is None:
        raise not_found("Display")
    return _out(d, _count(db, display_id))


@router.post("", response_model=DisplayOut, status_code=status.HTTP_201_CREATED)
def create_display(body: DisplayCreate, db: DB) -> DisplayOut:
    ensure_id_free(db, DisplayLocation, body.id, "Display")
    ensure_name_free(db, DisplayLocation, body.name, "A display")
    next_order = db.scalar(select(func.coalesce(func.max(DisplayLocation.sort_order) + 1, 0)))
    d = DisplayLocation(
        name=body.name, type=normalise_type(db, body.type), room=body.room,
        description=body.description, sort_order=next_order,
    )
    if body.id:
        d.id = body.id
    db.add(d)
    db.commit()
    return _out(d, 0)


@router.patch("/{display_id}", response_model=DisplayOut)
def update_display(display_id: uuid.UUID, body: DisplayUpdate, db: DB) -> DisplayOut:
    d = db.get(DisplayLocation, display_id)
    if d is None:
        raise not_found("Display")
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        ensure_name_free(db, DisplayLocation, changes["name"], "A display", exclude_id=display_id)
    if "type" in changes:
        changes["type"] = normalise_type(db, changes["type"])
    apply_changes(d, changes, FIELDS)
    db.commit()
    return _out(d, _count(db, display_id))


@router.delete("/{display_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_display(display_id: uuid.UUID, db: DB) -> None:
    d = db.get(DisplayLocation, display_id)
    if d is None:
        raise not_found("Display")
    db.delete(d)  # pins become unassigned (SET NULL)
    db.commit()


@router.get("/{display_id}/usage", response_model=UsageOut)
def display_usage(display_id: uuid.UUID, db: DB) -> UsageOut:
    if db.get(DisplayLocation, display_id) is None:
        raise not_found("Display")
    return UsageOut(pins=_count(db, display_id))


@router.put("/{display_id}/photo", response_model=DisplayOut)
def upload_display_photo(display_id: uuid.UUID, db: DB) -> DisplayOut:
    """TODO: reuse the image pipeline; store at displays/{id}/{uuid}/original.<ext>."""
    raise APIError(501, "not_implemented", "Display photo upload is not implemented yet")
