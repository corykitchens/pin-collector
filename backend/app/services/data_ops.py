"""Collection-wide data operations: CSV export, backup, restore, delete.

Backup format (a .zip):
    manifest.json             format, app version, schema revision, created_at, counts, missing media
    data/<table>.json         one JSON array of row objects per collection table
    media/<storage key>       every image the data refers to (originals + thumbnails), stored as-is

The account and its sessions are never included, and restore never touches them.
"""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
import zipfile
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import IO, Any

from sqlalchemy import Table, func, insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, selectinload

from app.db.base import Base
from app.models import Pin, PinPhoto
from app.schemas.pins import PinFilters
from app.services.images import derivative_keys
from app.services.pins import _apply_sort, filter_conditions
from app.services.storage import Storage, StorageError, validate_key

APP_VERSION = "0.1.0"
BACKUP_FORMAT = 1
ACCOUNT_TABLES = {"users", "sessions"}
MEDIA_KEY = re.compile(r"^(pins|artists)/[0-9a-f-]{36}(/[0-9a-f-]{36})?/[a-z]+\.(jpg|png|webp)$")
MAX_JSON_BYTES = 200 * 1024 * 1024
MAX_MEMBERS = 500_000


# Backups from older schema revisions that can still be restored, with what to leave out
# so they fit the current schema: (tables dropped, {table: columns dropped}).
LEGACY_REVISIONS: dict[str, tuple[set[str], dict[str, set[str]]]] = {
    # 0002 removed physical displays; their assignments are simply not restored.
    "0001_initial_schema": ({"display_locations"}, {"pins": {"display_location_id"}}),
}


class DataError(Exception):
    """A backup that can't be restored. `code` matches the API error codes."""

    def __init__(self, message: str, code: str = "invalid_backup") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def collection_tables() -> list[Table]:
    """The 10 collection tables, parents before children (insert order)."""
    import app.models  # noqa: F401  (register every table)

    return [t for t in Base.metadata.sorted_tables if t.name not in ACCOUNT_TABLES]


@lru_cache
def schema_revision() -> str:
    from alembic.script import ScriptDirectory

    return ScriptDirectory(str(Path(__file__).resolve().parents[2] / "alembic")).get_current_head() or "none"


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M")


# --------------------------------------------------------------------------- CSV

CSV_COLUMNS = [
    "name", "description", "category", "themes", "artist", "acquisition_date", "location", "city",
    "country", "event", "notes", "photo_count", "id", "created_at", "updated_at",
]
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: object) -> str:
    if value is None:
        return ""
    s = value.isoformat() if isinstance(value, (date, datetime)) else str(value)
    # Spreadsheet formula injection: a leading ' makes Excel/Sheets treat it as text.
    return "'" + s if s.startswith(_FORMULA_START) else s


def export_csv(db: Session, filters: PinFilters) -> str:
    photo_counts = dict(
        db.execute(select(PinPhoto.pin_id, func.count()).group_by(PinPhoto.pin_id)).tuples().all()
    )
    stmt = _apply_sort(select(Pin).where(*filter_conditions(filters)), filters).options(
        selectinload(Pin.category), selectinload(Pin.artist), selectinload(Pin.themes),
        selectinload(Pin.acquisition_location), selectinload(Pin.event),
    )
    out = io.StringIO()
    out.write("﻿")  # BOM so Excel opens UTF-8 correctly
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for pin in db.scalars(stmt).unique():
        loc = pin.acquisition_location
        w.writerow([_cell(v) for v in (
            pin.name, pin.description, pin.category.name if pin.category else None,
            "; ".join(t.name for t in pin.themes), pin.artist.name if pin.artist else None,
            pin.acquisition_date, pin.acquisition_location.name if pin.acquisition_location else None,
            loc.city if loc else None, loc.country if loc else None,
            pin.event.name if pin.event else None,
            pin.personal_notes, photo_counts.get(pin.id, 0), pin.id,
            pin.created_at, pin.updated_at,
        )])
    return out.getvalue()


# --------------------------------------------------------------------------- backup


def _json_value(v: object) -> object:
    if isinstance(v, (uuid.UUID,)):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def dump_tables(db: Session) -> dict[str, list[dict]]:
    out = {}
    for table in collection_tables():
        pk = list(table.primary_key.columns)
        rows = db.execute(select(table).order_by(*pk)).mappings().all()
        out[table.name] = [{k: _json_value(v) for k, v in row.items()} for row in rows]
    return out


def referenced_keys(data: dict[str, list[dict]]) -> list[str]:
    """Every storage key the data points at, with each image's thumbnails."""
    keys: list[str] = []
    for row in data.get("pin_photos", []):
        keys += derivative_keys(row["storage_key"])
    for row in data.get("artists", []):
        if row.get("profile_image_key"):
            keys += derivative_keys(row["profile_image_key"])
    return list(dict.fromkeys(keys))


class _Sink:
    """Write-only, unseekable buffer: zipfile streams into it, we drain it."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.pos = 0

    def write(self, b: bytes) -> int:
        self.buf += b
        self.pos += len(b)
        return len(b)

    def tell(self) -> int:
        return self.pos

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        out = bytes(self.buf)
        self.buf.clear()
        return out


@dataclass
class BackupPlan:
    data: dict[str, list[dict]]
    keys: list[str]
    filename: str = field(default_factory=lambda: f"pin-collection-{stamp()}.zip")


def plan_backup(db: Session) -> BackupPlan:
    """Reads everything from the database up front, so streaming needs no session."""
    data = dump_tables(db)
    return BackupPlan(data, referenced_keys(data))


def stream_backup(plan: BackupPlan, storage: Storage, prefetch: int = 8) -> Iterator[bytes]:
    """Yields the zip in pieces; memory stays at a few images regardless of collection size."""
    sink = _Sink()
    now = datetime.now().timetuple()[:6]
    zf = zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True)

    def put(name: str, payload: bytes, compress: int) -> None:
        info = zipfile.ZipInfo(name, date_time=now)
        info.compress_type = compress
        info.external_attr = 0o644 << 16
        zf.writestr(info, payload)

    for table, rows in plan.data.items():
        put(f"data/{table}.json", json.dumps(rows, ensure_ascii=False, indent=1).encode(), zipfile.ZIP_DEFLATED)
        yield sink.take()

    def fetch(key: str) -> bytes | None:
        obj = storage.open(key)
        return None if obj is None else b"".join(obj.chunks)

    missing: list[str] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(0, len(plan.keys), prefetch):  # bounded read-ahead
            batch = plan.keys[i : i + prefetch]
            for key, payload in zip(batch, pool.map(fetch, batch), strict=True):
                if payload is None:
                    missing.append(key)
                    continue
                put(f"media/{key}", payload, zipfile.ZIP_STORED)  # images are already compressed
                yield sink.take()

    manifest = {
        "format": BACKUP_FORMAT,
        "app": "pin-collector",
        "app_version": APP_VERSION,
        "schema_revision": schema_revision(),
        "created_at": datetime.now(UTC).isoformat(),
        "counts": {t: len(rows) for t, rows in plan.data.items()},
        "media_count": len(plan.keys) - len(missing),
        "missing_media": missing,
    }
    put("manifest.json", json.dumps(manifest, indent=1).encode(), zipfile.ZIP_DEFLATED)
    zf.close()
    yield sink.take()


# --------------------------------------------------------------------------- restore


@dataclass
class RestoreResult:
    counts: dict[str, int]
    files_written: int
    files_already_present: int
    files_removed: int
    missing_media: int


def _convert(table: Table, row: dict) -> dict:
    out: dict[str, Any] = {}
    for name, value in row.items():
        col = table.columns.get(name)
        if col is None:
            raise DataError(f"{table.name}: unknown column '{name}'")
        if value is None:
            out[name] = None
            continue
        try:
            py = col.type.python_type
        except NotImplementedError:
            py = None
        try:
            if py is uuid.UUID:
                value = uuid.UUID(str(value))
            elif py is datetime:
                value = datetime.fromisoformat(value)
            elif py is date:
                value = date.fromisoformat(value)
            elif py is bool and not isinstance(value, bool):
                raise ValueError("expected true/false")
            elif py is int and (isinstance(value, bool) or not isinstance(value, int)):
                raise ValueError("expected a whole number")
            elif py is str and not isinstance(value, str):
                raise ValueError("expected text")
        except (ValueError, TypeError) as e:
            raise DataError(f"{table.name}.{name}: {e}") from e
        out[name] = value
    return out


def read_backup(zf: zipfile.ZipFile, max_total_bytes: int) -> tuple[dict, dict[str, list[dict]], dict[str, zipfile.ZipInfo]]:
    """Validates the archive without writing anything. Returns (manifest, data, media members)."""
    infos = zf.infolist()
    if len(infos) > MAX_MEMBERS:
        raise DataError("The backup has too many files")
    if sum(i.file_size for i in infos) > max_total_bytes:
        raise DataError(f"The backup is larger than {max_total_bytes // 1024**3} GB once unpacked")

    tables = {t.name: t for t in collection_tables()}
    media: dict[str, zipfile.ZipInfo] = {}
    data_members: dict[str, zipfile.ZipInfo] = {}
    manifest_info = None
    for info in infos:
        name = info.filename
        if info.is_dir():
            continue
        if name == "manifest.json":
            manifest_info = info
        elif m := re.fullmatch(r"data/([a-z_]+)\.json", name):
            data_members[m.group(1)] = info  # checked against the schema once the manifest is read
        elif name.startswith("media/"):
            key = name[len("media/"):]
            try:
                validate_key(key)
            except StorageError as e:
                raise DataError(f"Unsafe file path in backup: {name}") from e
            if not MEDIA_KEY.match(key):
                raise DataError(f"Unexpected file in backup: {name}")
            media[key] = info
        else:
            raise DataError(f"Unexpected file in backup: {name}")

    if manifest_info is None:
        raise DataError("This isn't a Pin Collector backup (manifest.json is missing)")
    try:
        manifest = json.loads(zf.read(manifest_info))
    except (ValueError, zipfile.BadZipFile) as e:
        raise DataError("manifest.json is unreadable") from e
    if not isinstance(manifest, dict) or manifest.get("app") != "pin-collector":
        raise DataError("This isn't a Pin Collector backup")
    if manifest.get("format") != BACKUP_FORMAT:
        raise DataError(f"Unsupported backup format {manifest.get('format')!r}")
    revision = manifest.get("schema_revision")
    if revision == schema_revision():
        dropped_tables, dropped_columns = set(), {}
    elif revision in LEGACY_REVISIONS:
        dropped_tables, dropped_columns = LEGACY_REVISIONS[revision]
    else:
        raise DataError(
            f"This backup was made by a different version of the app (schema {revision}, "
            f"this app is {schema_revision()})",
            code="schema_mismatch",
        )
    for name in list(data_members):
        if name in dropped_tables:
            del data_members[name]
        elif name not in tables:
            raise DataError(f"Unexpected table in backup: {name}")
    missing_tables = set(tables) - set(data_members)
    if missing_tables:
        raise DataError(f"The backup is missing tables: {', '.join(sorted(missing_tables))}")

    data: dict[str, list[dict]] = {}
    for name, info in data_members.items():
        if info.file_size > MAX_JSON_BYTES:
            raise DataError(f"data/{name}.json is too large")
        try:
            rows = json.loads(zf.read(info))
        except (ValueError, zipfile.BadZipFile) as e:
            raise DataError(f"data/{name}.json is unreadable") from e
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise DataError(f"data/{name}.json must be a list of rows")
        drop = dropped_columns.get(name, set())
        data[name] = [_convert(tables[name], {k: v for k, v in r.items() if k not in drop}) for r in rows]
    return manifest, data, media


def restore_backup(
    db: Session,
    storage: Storage,
    archive: IO[bytes],
    max_total_bytes: int,
    workers: int = 4,
    progress: Callable[[str], None] = lambda _: None,
) -> RestoreResult:
    """Replace the whole collection with the backup's.

    1. validate everything (nothing written yet)
    2. upload images the storage doesn't already have
    3. replace all collection tables in one transaction
    4. delete stored images the restored data no longer refers to
    If 2 or 3 fails: the database is untouched and only the newly uploaded files are removed.
    """
    try:
        zf = zipfile.ZipFile(archive)
    except zipfile.BadZipFile as e:
        raise DataError("The file isn't a valid .zip") from e
    with zf:
        manifest, data, media = read_backup(zf, max_total_bytes)
        wanted = referenced_keys(data)
        before = storage.list_keys()

        to_write = [k for k in wanted if k in media and k not in before]
        missing = [k for k in wanted if k not in media and k not in before]
        written: list[str] = []

        try:
            if to_write:
                progress(f"Writing {len(to_write)} image file(s)…")
            # zipfile reads aren't thread-safe on one handle; read sequentially, upload in parallel
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                pending = []
                for key in to_write:
                    payload = zf.read(media[key])
                    written.append(key)
                    pending.append(pool.submit(storage.put, key, payload, _content_type(key)))
                    if len(pending) >= workers * 2:
                        pending.pop(0).result()
                for f in pending:
                    f.result()

            progress("Replacing the collection…")
            tables = collection_tables()
            names = ", ".join(t.name for t in tables)
            db.execute(text(f"TRUNCATE {names}"))
            for table in tables:
                rows = data[table.name]
                for i in range(0, len(rows), 1000):
                    db.execute(insert(table), rows[i : i + 1000])
            db.commit()
        except DBAPIError as e:
            db.rollback()
            _cleanup(storage, written, progress)
            detail = str(e.orig).splitlines()[0] if e.orig else str(e)
            raise DataError(f"The backup's data was rejected by the database: {detail}") from e
        except BaseException:
            db.rollback()
            _cleanup(storage, written, progress)
            raise

    # The collection is restored; files nothing refers to any more are garbage.
    keep = set(wanted)
    stale = [k for k in before if k not in keep]
    if stale:
        progress(f"Removing {len(stale)} image file(s) the restored collection doesn't use…")
        try:
            storage.delete_many(stale)
        except Exception as e:  # noqa: BLE001  (restore succeeded; leftovers are harmless)
            progress(f"  could not remove some files: {e}")
            stale = []
    return RestoreResult(
        counts={t: len(rows) for t, rows in data.items()},
        files_written=len(to_write),
        files_already_present=len([k for k in wanted if k in before]),
        files_removed=len(stale),
        missing_media=len(missing) + len(manifest.get("missing_media") or []),
    )


def _content_type(key: str) -> str:
    return {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[key.rsplit(".", 1)[1]]


def _cleanup(storage: Storage, keys: list[str], progress: Callable[[str], None]) -> None:
    if not keys:
        return
    progress(f"Removing {len(keys)} file(s) written by the failed restore…")
    try:
        storage.delete_many(keys)
    except Exception as e:  # noqa: BLE001
        progress(f"  could not remove some files: {e}")


# --------------------------------------------------------------------------- delete


def delete_collection(db: Session, storage: Storage) -> tuple[int, int]:
    """Empties every collection table and deletes all images. Returns (pins, files) removed."""
    pins = db.scalar(select(func.count()).select_from(Pin)) or 0
    names = ", ".join(t.name for t in collection_tables())
    db.execute(text(f"TRUNCATE {names}"))
    db.commit()
    keys = storage.list_keys()
    if keys:
        storage.delete_many(sorted(keys))
    return pins, len(keys)
