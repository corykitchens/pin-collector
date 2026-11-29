"""Pin photos: upload, set primary, reorder, delete.

Endpoints are plain `def` so FastAPI runs them in a worker thread; image processing
then never blocks other requests.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile, status
from sqlalchemy import func, select, update

from app.api.deps import DB, SettingsDep
from app.core.errors import APIError, not_found
from app.models import Pin, PinPhoto
from app.schemas.pins import PhotoOrderIn, PhotoOut, PhotoPrimaryIn
from app.services.images import ImageRejected, derivative_keys, process_image
from app.services.serializers import photo_out
from app.services.storage import get_storage

router = APIRouter(prefix="/pins/{pin_id}/photos", tags=["photos"])


def read_limited(file: UploadFile, limit: int) -> bytes:
    chunks, size = [], 0
    while chunk := file.file.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise APIError(413, "file_too_large", f"Images must be {limit // (1024 * 1024)} MB or smaller")
        chunks.append(chunk)
    return b"".join(chunks)


def _photos(db: DB, pin_id: uuid.UUID) -> list[PinPhoto]:
    return list(
        db.scalars(select(PinPhoto).where(PinPhoto.pin_id == pin_id).order_by(PinPhoto.sort_order, PinPhoto.id))
    )


@router.post("", response_model=PhotoOut, status_code=status.HTTP_201_CREATED)
def upload_photo(
    pin_id: uuid.UUID,
    db: DB,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    make_primary: Annotated[bool, Form()] = False,
) -> PhotoOut:
    if db.get(Pin, pin_id) is None:
        raise not_found("Pin")

    data = read_limited(file, settings.max_upload_bytes)
    try:
        img = process_image(data, max_edge=settings.max_image_edge)
    except ImageRejected as e:
        raise APIError(e.status, e.code, e.message)

    photo_id = uuid.uuid4()
    folder = f"pins/{pin_id}/{photo_id}"
    original_key = f"{folder}/original.{img.ext}"
    storage = get_storage()
    files = [
        (original_key, img.original, img.content_type),
        (f"{folder}/thumb.webp", img.thumb, "image/webp"),
        (f"{folder}/medium.webp", img.medium, "image/webp"),
    ]
    for key, payload, ctype in files:
        storage.put(key, payload, ctype)

    try:
        has_primary = db.scalar(
            select(func.count()).select_from(PinPhoto).where(PinPhoto.pin_id == pin_id, PinPhoto.is_primary)
        )
        next_order = db.scalar(select(func.coalesce(func.max(PinPhoto.sort_order) + 1, 0)).where(PinPhoto.pin_id == pin_id))
        primary = make_primary or not has_primary
        if primary:
            db.execute(update(PinPhoto).where(PinPhoto.pin_id == pin_id).values(is_primary=False))
        photo = PinPhoto(
            id=photo_id,
            pin_id=pin_id,
            storage_key=original_key,
            original_filename=(file.filename or "")[:255] or None,
            content_type=img.content_type,
            byte_size=len(img.original),
            width=img.width,
            height=img.height,
            is_primary=primary,
            sort_order=next_order,
        )
        db.add(photo)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete_many([k for k, _, _ in files])  # don't leave orphaned files behind
        raise
    return photo_out(photo)


@router.patch("/{photo_id}", response_model=PhotoOut)
def set_primary(pin_id: uuid.UUID, photo_id: uuid.UUID, body: PhotoPrimaryIn, db: DB) -> PhotoOut:
    photo = db.get(PinPhoto, photo_id)
    if photo is None or photo.pin_id != pin_id:
        raise not_found("Photo")
    db.execute(update(PinPhoto).where(PinPhoto.pin_id == pin_id, PinPhoto.id != photo_id).values(is_primary=False))
    db.flush()  # clear the old primary before setting the new one (partial unique index)
    photo.is_primary = True
    db.commit()
    return photo_out(photo)


@router.put("/order", response_model=list[PhotoOut])
def reorder(pin_id: uuid.UUID, body: PhotoOrderIn, db: DB) -> list[PhotoOut]:
    photos = {p.id: p for p in _photos(db, pin_id)}
    if not photos and db.get(Pin, pin_id) is None:
        raise not_found("Pin")
    if len(body.photo_ids) != len(set(body.photo_ids)) or set(body.photo_ids) != set(photos):
        raise APIError(
            422, "validation_error", "photo_ids must list each of the pin's photos exactly once",
            fields={"photo_ids": "Must contain exactly the pin's photos"},
        )
    for position, pid in enumerate(body.photo_ids):
        photos[pid].sort_order = position
    db.commit()
    return [photo_out(photos[pid]) for pid in body.photo_ids]


@router.delete("/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(pin_id: uuid.UUID, photo_id: uuid.UUID, db: DB, background: BackgroundTasks) -> None:
    photo = db.get(PinPhoto, photo_id)
    if photo is None or photo.pin_id != pin_id:
        raise not_found("Photo")
    was_primary = photo.is_primary
    keys = derivative_keys(photo.storage_key)
    db.delete(photo)
    db.flush()
    if was_primary:
        remaining = _photos(db, pin_id)
        if remaining:
            remaining[0].is_primary = True
    db.commit()
    background.add_task(get_storage().delete_many, keys)
