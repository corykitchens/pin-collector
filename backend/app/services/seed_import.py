"""Apply a workbook Plan to the database and image storage.

Rules (safe to re-run as the spreadsheet fills in):
  * Lookups and pins are matched by name, case-insensitively; pins are matched first by
    their stable id (derived from the first photo's file name), then by name.
  * Non-empty cells overwrite; empty cells leave what's already in the app alone. A non-empty
    themes cell replaces the pin's themes.
  * A photo already imported (same pin + file name) is skipped, so photos never double up.
  * Everything happens in one transaction. If anything fails, the database is rolled back
    and the image files uploaded by this run are deleted.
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
from app.services.images import process_image
from app.services.storage import Storage
from app.services.workbook import Plan, photo_uuid


class ImportFailed(Exception):
    pass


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
    storage: Storage,
    photo_files: dict[str, Path] | None,
    max_edge: int | None = 2560,
    workers: int = 4,
    progress: Callable[[str], None] = lambda _: None,
    dry_run: bool = False,
) -> Result:
    """photo_files=None skips photos entirely (metadata-only run).
    dry_run=True does every database step, counts the photos it would upload, then rolls back."""
    result = Result()
    uploaded: list[str] = []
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

        jobs: list[tuple[Pin, str, Path, uuid.UUID]] = []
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
                jobs.append((pin, filename, photo_files[filename], photo_id))
        db.flush()
        if dry_run:
            result.photos_planned = len(jobs)
            db.rollback()
            return result

        # --- photos: decode/resize/upload in parallel, rows added in sheet order --
        def work(job) -> tuple[str, str, int, int, int]:
            pin, filename, path, photo_id = job
            img = process_image(path.read_bytes(), max_edge=max_edge)
            folder = f"pins/{pin.id}/{photo_id}"
            files = [
                (f"{folder}/original.{img.ext}", img.original, img.content_type),
                (f"{folder}/thumb.webp", img.thumb, "image/webp"),
                (f"{folder}/medium.webp", img.medium, "image/webp"),
            ]
            for k, data, ctype in files:
                uploaded.append(k)  # record first: a failed put may still have written
                storage.put(k, data, ctype)
            return files[0][0], img.content_type, len(img.original), img.width, img.height

        if jobs:
            progress(f"Processing and uploading {len(jobs)} photo(s)…")
            pool = ThreadPoolExecutor(max_workers=max(1, workers))
            try:
                futures = [pool.submit(work, job) for job in jobs]
                for i, (job, future) in enumerate(zip(jobs, futures, strict=True), start=1):
                    pin, filename, _, photo_id = job
                    try:
                        key, ctype, size, width, height = future.result()
                    except Exception as e:
                        raise ImportFailed(f"{pin.name} ({filename}): {e}") from e
                    has_primary = any(ph.is_primary for ph in pin.photos)
                    next_order = max((ph.sort_order for ph in pin.photos), default=-1) + 1
                    pin.photos.append(
                        PinPhoto(
                            id=photo_id, storage_key=key, original_filename=filename[:255], content_type=ctype,
                            byte_size=size, width=width, height=height,
                            is_primary=not has_primary, sort_order=next_order,
                        )
                    )
                    result.photos_uploaded += 1
                    if i % 10 == 0 or i == len(jobs):
                        progress(f"  {i}/{len(jobs)} photos")
            finally:
                pool.shutdown(wait=True, cancel_futures=True)  # stop queued work before cleanup
        db.commit()
    except BaseException:
        db.rollback()
        if uploaded:
            progress(f"Rolled back; deleting {len(uploaded)} uploaded file(s)…")
            try:
                storage.delete_many(uploaded)
            except Exception as e:  # noqa: BLE001
                progress(f"  could not delete some files ({e}); they are unreferenced and safe to remove")
        raise
    return result


def count_existing(db: Session) -> dict[str, int]:
    return {
        name: db.scalar(select(func.count()).select_from(model)) or 0
        for name, model in (("pins", Pin), ("photos", PinPhoto), ("categories", Category), ("themes", Theme))
    }
