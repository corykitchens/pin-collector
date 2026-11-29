"""Search suggestions and data operations (export, backup, restore, storage)."""

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import DB
from app.core.errors import APIError
from app.models import PinPhoto
from app.schemas.stats import StorageUsage
from app.services.storage import get_storage

router = APIRouter(tags=["data"])


@router.get("/storage/usage", response_model=StorageUsage)
def storage_usage(db: DB) -> StorageUsage:
    total_bytes, objects = get_storage().usage()
    photos = db.scalar(select(func.count()).select_from(PinPhoto)) or 0
    return StorageUsage(total_bytes=total_bytes, object_count=objects, pin_photo_count=photos)


# ---------- not yet implemented (requirements v4.1, sections 12.2 and 12.9) ----------

def _todo(what: str) -> APIError:
    return APIError(501, "not_implemented", f"{what} is not implemented yet")


@router.get("/search/suggest")
def suggest(q: str) -> dict:
    """TODO: grouped autocomplete (pins, artists, themes, categories, locations, events)."""
    raise _todo("Search suggestions")


@router.get("/export/pins.csv")
def export_csv() -> None:
    """TODO: accept PinFilters; UTF-8 BOM; formula-injection protection; one row per pin."""
    raise _todo("CSV export")


@router.get("/backup")
def backup() -> None:
    """TODO: zip of manifest.json, data/<table>.json (10 collection tables), media/..."""
    raise _todo("Backup")


@router.post("/restore")
def restore() -> None:
    """TODO: multipart zip + confirm="REPLACE"; validate; replace in one transaction."""
    raise _todo("Restore")


@router.delete("/collection")
def delete_collection() -> None:
    """TODO: body {confirm: "DELETE"}; empty collection tables and storage; keep the account."""
    raise _todo("Delete collection")
