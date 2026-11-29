"""Serve stored images behind the login."""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentSession
from app.core.errors import not_found
from app.services.storage import StorageError, get_storage

router = APIRouter(tags=["media"])

# Keys are unique per upload and never overwritten, so browsers may cache forever.
CACHE = "private, max-age=31536000, immutable"


@router.get("/media/{key:path}", response_class=StreamingResponse)
def get_media(key: str, _: CurrentSession) -> StreamingResponse:
    try:
        obj = get_storage().open(key)
    except StorageError:
        raise not_found("Image")
    if obj is None:
        raise not_found("Image")
    headers = {"Cache-Control": CACHE}
    if obj.size is not None:
        headers["Content-Length"] = str(obj.size)
    return StreamingResponse(obj.chunks, media_type=obj.content_type, headers=headers)
