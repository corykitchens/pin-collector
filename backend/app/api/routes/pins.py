"""Pins: gallery query, CRUD, similar names, batch and bulk operations."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Response, status

from app.api.deps import DB
from app.core.errors import APIError, not_found
from app.models import Pin
from app.schemas.common import Page
from app.schemas.pins import (
    BatchRequest,
    BatchResponse,
    BulkUpdateRequest,
    BulkUpdateResponse,
    PinCreate,
    PinDetail,
    PinFilters,
    PinIds,
    PinSummary,
    PinUpdate,
)
from app.services import pins as svc
from app.services.images import derivative_keys
from app.services.serializers import pin_detail, pin_summary
from app.services.storage import get_storage

router = APIRouter(prefix="/pins", tags=["pins"])

SCALAR_FIELDS = (
    "name",
    "description",
    "category_id",
    "artist_id",
    "acquisition_date",
    "acquisition_location_id",
    "event_id",
    "personal_notes",
)


@router.get("", response_model=Page[PinSummary])
def list_pins(db: DB, filters: Annotated[PinFilters, Query()]) -> Page[PinSummary]:
    pins, total = svc.search_pins(db, filters)
    return Page(items=[pin_summary(p) for p in pins], total=total, page=filters.page, page_size=filters.page_size)


@router.get("/ids", response_model=PinIds)
def matching_ids(db: DB, filters: Annotated[PinFilters, Query()]) -> PinIds:
    """IDs of every pin matching the gallery filters (first 500), for "select all"."""
    ids, total = svc.matching_ids(db, filters)
    return PinIds(ids=ids, total=total)


@router.get("/similar", response_model=list[PinSummary])
def similar(
    db: DB,
    name: Annotated[str, Query(min_length=2, max_length=200)],
    exclude_id: uuid.UUID | None = None,
) -> list[PinSummary]:
    return [pin_summary(p) for p in svc.similar_pins(db, name.strip(), exclude_id)]


@router.get("/{pin_id}", response_model=PinDetail)
def read_pin(pin_id: uuid.UUID, db: DB) -> PinDetail:
    pin = svc.get_pin(db, pin_id)
    if pin is None:
        raise not_found("Pin")
    return pin_detail(pin)


@router.post("", response_model=PinDetail, status_code=status.HTTP_201_CREATED)
def create_pin(body: PinCreate, db: DB, response: Response) -> PinDetail:
    if body.id is not None and (existing := svc.get_pin(db, body.id)) is not None:
        response.status_code = status.HTTP_200_OK  # retry of an already-created pin
        return pin_detail(existing)

    values = body.model_dump(include=set(SCALAR_FIELDS))
    svc.check_refs(db, values)
    pin = Pin(**values)
    if body.id is not None:
        pin.id = body.id
    pin.themes = svc.load_themes(db, body.theme_ids)
    db.add(pin)
    db.commit()
    return pin_detail(svc.get_pin(db, pin.id))  # type: ignore[arg-type]


@router.patch("/{pin_id}", response_model=PinDetail)
def update_pin(pin_id: uuid.UUID, body: PinUpdate, db: DB) -> PinDetail:
    pin = svc.get_pin(db, pin_id)
    if pin is None:
        raise not_found("Pin")
    changes = body.model_dump(exclude_unset=True)
    svc.check_refs(db, changes)
    for field in SCALAR_FIELDS:
        if field in changes:
            setattr(pin, field, changes[field])
    if "theme_ids" in changes:
        pin.themes = svc.load_themes(db, changes["theme_ids"] or [])
    db.commit()
    db.expire_all()
    return pin_detail(svc.get_pin(db, pin_id))  # type: ignore[arg-type]


@router.delete("/{pin_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pin(pin_id: uuid.UUID, db: DB, background: BackgroundTasks) -> None:
    pin = svc.get_pin(db, pin_id)
    if pin is None:
        raise not_found("Pin")
    keys = [k for photo in pin.photos for k in derivative_keys(photo.storage_key)]
    db.delete(pin)
    db.commit()
    # Files are removed only after the database change is committed.
    if keys:
        background.add_task(get_storage().delete_many, keys)


# ---------- not yet implemented (designed in requirements v4.1, section 12.5) ----------

@router.post("/batch", response_model=BatchResponse)
def batch_create(body: BatchRequest, db: DB) -> BatchResponse:
    """TODO: validate each item separately, merge defaults (explicit null overrides),
    save each in its own savepoint (db.begin_nested()), report created / already_created / failed."""
    raise APIError(501, "not_implemented", "Batch add is not implemented yet")


@router.post("/bulk-update", response_model=BulkUpdateResponse)
def bulk_update(body: BulkUpdateRequest, db: DB) -> BulkUpdateResponse:
    """Set or clear artist/category/event/location and add/remove themes on up to 500 pins,
    in one transaction."""
    return BulkUpdateResponse(updated=svc.bulk_update(db, body.pin_ids, body.changes))
