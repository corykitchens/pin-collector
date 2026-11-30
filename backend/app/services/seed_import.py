"""Apply a workbook Plan to the database and image storage.

Rules (safe to re-run as the spreadsheet fills in):
  * Lookups and pins are matched by name, case-insensitively; pins are matched first by
    their stable id (derived from the first photo's file name), then by name.
  * Non-empty cells overwrite; empty cells leave what's already in the app alone. A non-empty
    themes cell replaces the pin's themes.
  * A photo already imported (same pin + file name) is skipped, so photos never double up.
  * Three phases, so no database transaction is open during the long upload:
      1. plan:   do every database step in a transaction, list the photos to upload, roll back
      2. upload: process + upload photos (parallel, no database connection in use)
      3. write:  redo the database steps plus the photo rows, commit (takes seconds)
    If phase 2 or 3 fails, the database is untouched and the uploaded files are deleted.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Artist, ArtistLink, Category, DisplayLocation, Event, Location, Pin, PinPhoto, Theme
from app.services.images import derivative_keys, process_image
from app.services.storage import Storage
from app.services.workbook import Plan, photo_uuid


class ImportFailed(Exception):
    pass


@dataclass
class PhotoJob:
    pin_id: uuid.UUID
    pin_name: str
    filename: str
    path: Path
    photo_id: uuid.UUID


@dataclass
class PhotoMeta:
    key: str  # original's storage key
    content_type: str
    size: int
    width: int
    height: int


@dataclass
class Counts:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


@dataclass
class Result:
    counts: dict[str, Counts] = field(default_factory=dict)
    photos_uploaded: int = 0
    photos_skipped: int = 0
    photos_planned: int = 0
    jobs: list[PhotoJob] = field(default_factory=list)

    def bump(self, kind: str, outcome: str) -> None:
        c = self.counts.setdefault(kind, Counts())
        setattr(c, outcome, getattr(c, outcome) + 1)


def _set(obj, **values) -> bool:
    """Assign non-empty values that differ; returns True if anything changed."""
    changed = False
    for attr, value in values.items():
        if value is not None and getattr(obj, attr) != value:
            setattr(obj, attr, value)
            changed = True
    return changed


def _by_name(db: Session, model) -> dict[str, object]:
    out: dict[str, object] = {}
    for obj in db.scalars(select(model).order_by(model.created_at)):
        out.setdefault(" ".join(obj.name.split()).casefold(), obj)
    return out


def _upsert(db: Session, result: Result, kind: str, existing: dict, k: str, model, name: str, **values):
    obj = existing.get(k)
    if obj is None:
        obj = model(name=name, **{a: v for a, v in values.items() if v is not None})
        db.add(obj)
        existing[k] = obj
        result.bump(kind, "created")
    else:
        result.bump(kind, "updated" if _set(obj, **values) else "unchanged")
    return obj


def apply_plan(
    db: Session,
    plan: Plan,
    photo_files: dict[str, Path] | None,
    photos: dict[uuid.UUID, PhotoMeta] | None = None,
    dry_run: bool = False,
) -> Result:
    """Database steps. photo_files=None ignores photos. With dry_run=True the photos to upload
    are returned in result.jobs and everything is rolled back; otherwise each of those photos
    must be in `photos` (already uploaded) and the transaction is committed."""
    result = Result()
    try:
        cats = _by_name(db, Category)
        categories = {
            k: _upsert(db, result, "categories", cats, k, Category, v.name, description=v.description)
            for k, v in plan.categories.items()
        }
        ths = _by_name(db, Theme)
        themes = {
            k: _upsert(db, result, "themes", ths, k, Theme, v.name, description=v.description)
            for k, v in plan.themes.items()
        }

        arts = _by_name(db, Artist)
        artists = {}
        for k, a in plan.artists.items():
            artist = artists[k] = _upsert(db, result, "artists", arts, k, Artist, a.name, personal_notes=a.notes)
            have = {link.url for link in artist.links}
            for label, url in a.links:
                if url not in have:
                    artist.links.append(ArtistLink(label=label, url=url, sort_order=len(artist.links)))
                    have.add(url)

        locs = _by_name(db, Location)
        locations = {
            k: _upsert(
                db, result, "locations", locs, k, Location, loc.name,
                city=loc.city, region=loc.region, country=loc.country, description=loc.description,
            )
            for k, loc in plan.locations.items()
        }
        evs = _by_name(db, Event)
        events = {}
        for k, e in plan.events.items():
            ev = events[k] = _upsert(
                db, result, "events", evs, k, Event, e.name,
                start_date=e.start_date, end_date=e.end_date, description=e.description,
            )
            if e.location and ev.location is None:
                ev.location = locations[e.location]

        disps = _by_name(db, DisplayLocation)
        displays = {}
        for k, d in plan.displays.items():
            kind = None if k in disps else ("Banner" if "banner" in k else "Display")  # keep an existing type
            displays[k] = _upsert(db, result, "displays", disps, k, DisplayLocation, d.name, type=kind)
        db.flush()

        # --- pins -------------------------------------------------------------
        by_id = {p.id: p for p in db.scalars(select(Pin).where(Pin.id.in_([r.id for r in plan.pins])))}
        by_name: dict[str, Pin] = {}
        for pin in db.scalars(select(Pin)):
            by_name.setdefault(" ".join(pin.name.split()).casefold(), pin)

        for row in plan.pins:
            pin = by_id.get(row.id) or by_name.get(" ".join(row.name.split()).casefold())
            values = dict(
                description=row.description,
                category=categories.get(row.category) if row.category else None,
                artist=artists.get(row.artist) if row.artist else None,
                acquisition_date=row.acquisition_date,
                acquisition_location=locations.get(row.location) if row.location else None,
                event=events.get(row.event) if row.event else None,
                display_location=displays.get(row.display) if row.display else None,
                personal_notes=row.notes,
            )
            if pin is None:
                pin = Pin(id=row.id, name=row.name, **{a: v for a, v in values.items() if v is not None})
                pin.themes = [themes[t] for t in row.themes]
                db.add(pin)
                result.bump("pins", "created")
            else:
                changed = _set(pin, name=row.name, **values)
                if row.themes and {t.id for t in pin.themes} != {themes[t].id for t in row.themes}:
                    pin.themes = [themes[t] for t in row.themes]
                    changed = True
                result.bump("pins", "updated" if changed else "unchanged")

            if photo_files is None:
                continue
            existing_names = {(ph.original_filename or "").casefold() for ph in pin.photos}
            for filename in row.photos:
                photo_id = photo_uuid(pin.id, filename)
                if filename.casefold() in existing_names or any(ph.id == photo_id for ph in pin.photos):
                    result.photos_skipped += 1
                    continue
                if dry_run:
                    result.jobs.append(PhotoJob(pin.id, pin.name, filename, photo_files[filename], photo_id))
                    continue
                meta = (photos or {}).get(photo_id)
                if meta is None:
                    raise ImportFailed(f"{pin.name} ({filename}) wasn't uploaded; the collection changed mid-import, run again")
                has_primary = any(ph.is_primary for ph in pin.photos)
                next_order = max((ph.sort_order for ph in pin.photos), default=-1) + 1
                pin.photos.append(
                    PinPhoto(
                        id=photo_id, storage_key=meta.key, original_filename=filename[:255],
                        content_type=meta.content_type, byte_size=meta.size, width=meta.width,
                        height=meta.height, is_primary=not has_primary, sort_order=next_order,
                    )
                )
                result.photos_uploaded += 1
        db.flush()
        if dry_run:
            result.photos_planned = len(result.jobs)
            db.rollback()
        else:
            db.commit()
    except BaseException:
        db.rollback()
        raise
    return result


def upload_photos(
    storage: Storage,
    jobs: list[PhotoJob],
    max_edge: int | None = 2560,
    workers: int = 2,
    progress: Callable[[str], None] = lambda _: None,
) -> dict[uuid.UUID, PhotoMeta]:
    """Process and upload each photo. On any failure, deletes what was uploaded and raises."""
    uploaded: list[str] = []

    def work(job: PhotoJob) -> PhotoMeta:
        img = process_image(job.path.read_bytes(), max_edge=max_edge)
        folder = f"pins/{job.pin_id}/{job.photo_id}"
        files = [
            (f"{folder}/original.{img.ext}", img.original, img.content_type),
            (f"{folder}/thumb.webp", img.thumb, "image/webp"),
            (f"{folder}/medium.webp", img.medium, "image/webp"),
        ]
        for k, data, ctype in files:
            uploaded.append(k)  # record first: a failed put may still have written
            storage.put(k, data, ctype)
        return PhotoMeta(files[0][0], img.content_type, len(img.original), img.width, img.height)

    done: dict[uuid.UUID, PhotoMeta] = {}
    if not jobs:
        return done
    progress(f"Processing and uploading {len(jobs)} photo(s), {max(1, workers)} at a time…")
    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        futures = [pool.submit(work, job) for job in jobs]
        for i, (job, future) in enumerate(zip(jobs, futures, strict=True), start=1):
            try:
                done[job.photo_id] = future.result()
            except Exception as e:
                raise ImportFailed(f"{job.pin_name} ({job.filename}): {e.__class__.__name__}: {e}") from e
            progress(f"  {i}/{len(jobs)}  {job.filename}  {job.pin_name}")
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)  # stop queued work before cleanup
        delete_uploads(storage, uploaded, progress)
        raise
    pool.shutdown(wait=True)
    return done


def delete_uploads(storage: Storage, keys: list[str], progress: Callable[[str], None] = lambda _: None) -> None:
    if not keys:
        return
    progress(f"Deleting {len(keys)} uploaded file(s)…")
    try:
        storage.delete_many(keys)
    except Exception as e:  # noqa: BLE001
        progress(f"  could not delete some files ({e}); they are unreferenced and safe to remove")


def run_import(
    db: Session,
    plan: Plan,
    storage: Storage,
    photo_files: dict[str, Path] | None,
    max_edge: int | None = 2560,
    workers: int = 2,
    progress: Callable[[str], None] = lambda _: None,
    before_upload: Callable[[], None] = lambda: None,
) -> Result:
    """All three phases. Database or upload failures leave nothing behind."""
    jobs = apply_plan(db, plan, photo_files, dry_run=True).jobs
    before_upload()
    photos = upload_photos(storage, jobs, max_edge=max_edge, workers=workers, progress=progress)
    progress("Writing to the database…")
    try:
        return apply_plan(db, plan, photo_files, photos=photos)
    except BaseException:
        delete_uploads(storage, [k for m in photos.values() for k in derivative_keys(m.key)], progress)
        raise


def count_existing(db: Session) -> dict[str, int]:
    return {
        name: db.scalar(select(func.count()).select_from(model)) or 0
        for name, model in (("pins", Pin), ("photos", PinPhoto), ("categories", Category), ("themes", Theme))
    }
