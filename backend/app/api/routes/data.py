"""Search suggestions and data operations (export, backup, restore, delete, storage)."""

import threading
from dataclasses import asdict
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select

from app.api.deps import DB, SettingsDep
from app.core.errors import APIError
from app.models import PinPhoto
from app.schemas.pins import PinFilters
from app.schemas.stats import DeleteCollectionIn, DeleteCollectionOut, RestoreOut, StorageUsage
from app.services import data_ops
from app.services.storage import get_storage

router = APIRouter(tags=["data"])

# Restore and delete rewrite everything; never let two run at once.
_exclusive = threading.Lock()


@router.get("/storage/usage", response_model=StorageUsage)
def storage_usage(db: DB) -> StorageUsage:
    total_bytes, objects = get_storage().usage()
    photos = db.scalar(select(func.count()).select_from(PinPhoto)) or 0
    return StorageUsage(total_bytes=total_bytes, object_count=objects, pin_photo_count=photos)


@router.get("/export/pins.csv", response_class=Response)
def export_csv(db: DB, filters: Annotated[PinFilters, Query()]) -> Response:
    body = data_ops.export_csv(db, filters)
    return Response(
        body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pins-{date.today().isoformat()}.csv"'},
    )


@router.get("/backup", response_class=StreamingResponse)
def backup(db: DB) -> StreamingResponse:
    plan = data_ops.plan_backup(db)  # all database reads happen here, before streaming starts
    return StreamingResponse(
        data_ops.stream_backup(plan, get_storage()),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{plan.filename}"', "Cache-Control": "no-store"},
    )


@router.post("/restore", response_model=RestoreOut)
def restore(
    db: DB,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    confirm: Annotated[str, Form()] = "",
) -> RestoreOut:
    if confirm != "REPLACE":
        raise APIError(422, "confirmation_required", 'Type REPLACE to confirm', fields={"confirm": 'Must be "REPLACE"'})
    if file.size is not None and file.size > settings.max_restore_bytes:
        raise APIError(413, "file_too_large", "The backup is too large")
    if not _exclusive.acquire(blocking=False):
        raise APIError(409, "busy", "Another restore or delete is already running")
    try:
        result = data_ops.restore_backup(db, get_storage(), file.file, settings.max_restore_bytes)
    except data_ops.DataError as e:
        raise APIError(422, e.code, e.message) from e
    finally:
        _exclusive.release()
    return RestoreOut(**asdict(result))


@router.delete("/collection", response_model=DeleteCollectionOut)
def delete_collection(body: DeleteCollectionIn, db: DB) -> DeleteCollectionOut:
    if body.confirm != "DELETE":
        raise APIError(422, "confirmation_required", "Type DELETE to confirm", fields={"confirm": 'Must be "DELETE"'})
    if not _exclusive.acquire(blocking=False):
        raise APIError(409, "busy", "Another restore or delete is already running")
    try:
        pins, files = data_ops.delete_collection(db, get_storage())
    finally:
        _exclusive.release()
    return DeleteCollectionOut(pins_deleted=pins, files_deleted=files)


# ---------- not yet implemented (requirements v4.2, section 12.2) ----------

@router.get("/search/suggest")
def suggest(q: str) -> dict:
    """TODO: grouped autocomplete (pins, artists, themes, categories, locations, events)."""
    raise APIError(501, "not_implemented", "Search suggestions is not implemented yet")
