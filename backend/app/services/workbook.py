"""Read and validate the seed workbook (.xlsx) into a plain import plan.

Pure Python + openpyxl, no database: everything here can be checked before anything
is written. `app.services.seed_import` applies the plan.

Tabs (header row 1, one record per row; extra columns such as pin_count are ignored):
    Pins        name, description, category, themes, artist, acquisition_date,
                location, city, country, event, display, notes, photos
    Categories  name, description
    Themes      name, description
    Artists     name, type, link, notes
    Locations   name, city, region, country, description
    Events      name, start_date, end_date, location, description

`photos` (also accepted as `photo`, `filename`, `image_filename`) holds one or more
file names separated by ";" — with or without an extension; ".jpg" is assumed.
"""

from __future__ import annotations

import difflib
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

# Stable ids so re-running the import updates the same pins instead of duplicating them.
NAMESPACE = uuid.UUID("6f0c1a52-8d0e-4b8e-9a4b-7f1c2b6e9d31")
PHOTO_COLUMNS = ("photos", "photo", "filename", "image_filename")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
SUMMARY_ROW = re.compile(r"^(total\b|pins without\b)", re.I)  # formula rows at the end of lookup tabs
LIMITS = {"pin": 200, "category": 100, "theme": 100, "artist": 200, "location": 200, "event": 200, "display": 200}


def key(name: str) -> str:
    """Names are unique case-insensitively, matching the database indexes."""
    return " ".join(name.split()).casefold()


def pin_uuid(first_photo: str | None, name: str) -> uuid.UUID:
    basis = f"photo:{Path(first_photo).stem.casefold()}" if first_photo else f"name:{key(name)}"
    return uuid.uuid5(NAMESPACE, basis)


def photo_uuid(pin_id: uuid.UUID, filename: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{pin_id}:{Path(filename).stem.casefold()}")


# --------------------------------------------------------------------------- data


@dataclass
class Issue:
    level: str  # "error" blocks --commit; "warning" is informational
    sheet: str
    row: int | None
    message: str

    def __str__(self) -> str:
        where = f"{self.sheet} row {self.row}" if self.row else self.sheet
        return f"{self.level.upper():7} {where}: {self.message}"


@dataclass
class Lookup:
    name: str
    description: str | None = None
    used: int = 0  # pins referencing it
    from_tab: bool = False


@dataclass
class ArtistRow:
    name: str
    notes: str | None = None
    links: list[tuple[str, str]] = field(default_factory=list)  # (label, url)
    used: int = 0


@dataclass
class LocationRow:
    name: str
    city: str | None = None
    region: str | None = None
    country: str | None = None
    description: str | None = None
    used: int = 0


@dataclass
class EventRow:
    name: str
    start_date: date | None = None
    end_date: date | None = None
    location: str | None = None  # key into locations, if matched
    description: str | None = None
    used: int = 0


@dataclass
class PinRow:
    row: int
    id: uuid.UUID
    name: str
    description: str | None
    category: str | None  # keys
    themes: list[str]
    artist: str | None
    acquisition_date: date | None
    location: str | None
    event: str | None
    display: str | None
    notes: str | None
    photos: list[str]  # file names with extension


@dataclass
class Plan:
    categories: dict[str, Lookup] = field(default_factory=dict)
    themes: dict[str, Lookup] = field(default_factory=dict)
    artists: dict[str, ArtistRow] = field(default_factory=dict)
    locations: dict[str, LocationRow] = field(default_factory=dict)
    events: dict[str, EventRow] = field(default_factory=dict)
    displays: dict[str, Lookup] = field(default_factory=dict)
    pins: list[PinRow] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    skipped_unused: dict[str, list[str]] = field(default_factory=dict)
    case_variants: dict[str, dict[str, set[str]]] = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def photo_count(self) -> int:
        return sum(len(p.photos) for p in self.pins)


# --------------------------------------------------------------------------- cells


def text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # 2022.0 -> "2022", 20261129.0 -> "20261129"
    s = " ".join(str(value).split())
    return s or None


def split_list(value: object) -> list[str]:
    s = text(value)
    return [p.strip() for p in re.split(r"[;,]", s) if p.strip()] if s else []


_FULL_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y")
_MONTH_FORMATS = ("%Y-%m", "%m/%Y", "%b %Y", "%B %Y")


def parse_date(value: object) -> tuple[date | None, str | None]:
    """Returns (date, problem). Month-only values become the 1st (the app's convention);
    a bare year can't be stored as a date, so it is reported instead."""
    if value is None or value == "":
        return None, None
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    s = text(value)
    assert s is not None
    if re.fullmatch(r"\d{4}", s):
        return None, f"'{s}' is only a year; dates need at least a month (e.g. {s}-06)"
    cleaned = s.replace(",", "")
    for fmt in _FULL_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date(), None
        except ValueError:
            pass
    for fmt in _MONTH_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().replace(day=1), None
        except ValueError:
            pass
    return None, f"'{s}' is not a date I can read (use YYYY-MM-DD or YYYY-MM)"


def link_label(url: str) -> str:
    host = re.sub(r"^https?://", "", url, flags=re.I).split("/")[0].lower()
    for needle, label in (
        ("etsy", "Etsy"), ("instagram", "Instagram"), ("tiktok", "TikTok"), ("twitter", "X"), ("x.com", "X"),
        ("facebook", "Facebook"), ("threads", "Threads"), ("bsky", "Bluesky"), ("patreon", "Patreon"),
        ("kickstarter", "Kickstarter"), ("youtube", "YouTube"), ("shopify", "Shop"),
    ):
        if needle in host:
            return label
    return "Website"


# --------------------------------------------------------------------------- reading


def _rows(wb, sheet: str) -> list[tuple[int, dict[str, object]]]:
    if sheet not in wb.sheetnames:
        return []
    ws = wb[sheet]
    it = ws.iter_rows(values_only=True)
    header = next(it, None) or ()
    cols = [(text(h) or "").lower().replace(" ", "_") for h in header]
    out = []
    for n, values in enumerate(it, start=2):
        if not any(v not in (None, "") for v in values):
            continue
        out.append((n, {c: v for c, v in zip(cols, values) if c}))
    return out


def _check_len(plan: Plan, sheet: str, row: int | None, kind: str, name: str) -> None:
    if len(name) > LIMITS[kind]:
        plan.issues.append(Issue("error", sheet, row, f"{kind} name is longer than {LIMITS[kind]} characters"))


def _similar(name: str, existing: dict[str, Lookup]) -> str | None:
    k = key(name)
    for other in existing.values():
        ok = key(other.name)
        short, long_ = sorted((k, ok), key=len)
        if ok != k and long_.startswith(short) and len(long_) - len(short) <= 2:  # Fox / Foxes
            return other.name
    match = difflib.get_close_matches(k, [key(o.name) for o in existing.values()], n=1, cutoff=0.9)
    return next((o.name for o in existing.values() if match and key(o.name) == match[0]), None)


def read_workbook(path: str | Path, pin_sheet: str = "Pins", include_unused: bool = False) -> Plan:
    wb = load_workbook(path, data_only=True, read_only=True)
    plan = Plan()
    if pin_sheet not in wb.sheetnames:
        plan.issues.append(Issue("error", pin_sheet, None, f"sheet not found (sheets: {', '.join(wb.sheetnames)})"))
        return plan

    # --- simple lookups --------------------------------------------------------
    for sheet, target, kind in (("Categories", plan.categories, "category"), ("Themes", plan.themes, "theme")):
        for n, r in _rows(wb, sheet):
            name = text(r.get("name"))
            if not name or (SUMMARY_ROW.match(name) and not text(r.get("description"))):
                continue
            _check_len(plan, sheet, n, kind, name)
            k = key(name)
            if k in target:
                plan.issues.append(Issue("warning", sheet, n, f"duplicate '{name}' (kept the first)"))
                continue
            target[k] = Lookup(name, text(r.get("description")), from_tab=True)

    for n, r in _rows(wb, "Artists"):
        name = text(r.get("name"))
        if not name:
            continue
        _check_len(plan, "Artists", n, "artist", name)
        k = key(name)
        if k in plan.artists:
            plan.issues.append(Issue("warning", "Artists", n, f"duplicate '{name}' (kept the first)"))
            continue
        links = []
        for url in re.split(r"[\s;]+", text(r.get("link")) or ""):
            if not url:
                continue
            if not re.match(r"^https?://", url, re.I):
                if "." in url and " " not in url:
                    url = "https://" + url
                else:
                    plan.issues.append(Issue("warning", "Artists", n, f"skipped link '{url}' (not a web address)"))
                    continue
            if len(url) <= 500:
                links.append((link_label(url), url))
        plan.artists[k] = ArtistRow(name, text(r.get("notes")), links)

    for n, r in _rows(wb, "Locations"):
        name = text(r.get("name"))
        if not name:
            continue
        _check_len(plan, "Locations", n, "location", name)
        k = key(name)
        if k in plan.locations:
            plan.issues.append(Issue("warning", "Locations", n, f"duplicate '{name}' (kept the first)"))
            continue
        plan.locations[k] = LocationRow(
            name, text(r.get("city")), text(r.get("region")), text(r.get("country")), text(r.get("description"))
        )

    for n, r in _rows(wb, "Events"):
        name = text(r.get("name"))
        if not name:
            continue
        _check_len(plan, "Events", n, "event", name)
        k = key(name)
        if k in plan.events:
            plan.issues.append(Issue("warning", "Events", n, f"duplicate '{name}' (kept the first)"))
            continue
        start, p1 = parse_date(r.get("start_date"))
        end, p2 = parse_date(r.get("end_date"))
        for p in (p1, p2):
            if p:
                plan.issues.append(Issue("warning", "Events", n, f"{name}: {p}; left the date empty"))
        if end and not start:
            start = end
        if start and end and end < start:
            plan.issues.append(Issue("error", "Events", n, f"{name}: end_date is before start_date"))
        description = text(r.get("description"))
        loc_text = text(r.get("location"))
        loc_key = _match_location(plan, loc_text)
        if loc_text and not loc_key:
            # Keep what was written rather than lose it; link it in the app later.
            description = f"{description}. Location: {loc_text}" if description else f"Location: {loc_text}"
            plan.issues.append(
                Issue("warning", "Events", n, f"{name}: location '{loc_text}' isn't on the Locations tab; noted in the description")
            )
        plan.events[k] = EventRow(name, start, end, loc_key, description)

    # --- pins ------------------------------------------------------------------
    rows = _rows(wb, pin_sheet)
    photo_col = next((c for c in PHOTO_COLUMNS if rows and any(c in r for _, r in rows)), None)
    seen_files: dict[str, int] = {}
    seen_names: dict[str, int] = {}
    seen_ids: set[uuid.UUID] = set()

    for n, r in rows:
        name = text(r.get("name"))
        photos = [_with_ext(f) for f in split_list(r.get(photo_col))] if photo_col else []
        if not name:
            if photos or any(text(v) for c, v in r.items() if c != "id"):
                plan.issues.append(Issue("error", pin_sheet, n, "pin has no name"))
            continue
        _check_len(plan, pin_sheet, n, "pin", name)
        if (k := key(name)) in seen_names:
            plan.issues.append(Issue("warning", pin_sheet, n, f"'{name}' has the same name as row {seen_names[k]}"))
        seen_names.setdefault(k, n)
        for f in photos:
            fk = Path(f).stem.casefold()
            if fk in seen_files:
                plan.issues.append(Issue("error", pin_sheet, n, f"photo '{f}' is also used on row {seen_files[fk]}"))
            seen_files.setdefault(fk, n)

        explicit = _uuid(r.get("id"))
        pid = explicit or pin_uuid(photos[0] if photos else None, name)
        if pid in seen_ids:
            plan.issues.append(Issue("error", pin_sheet, n, "duplicate pin (same id / first photo as an earlier row)"))
            continue
        seen_ids.add(pid)

        category = _use(plan, plan.categories, text(r.get("category")), pin_sheet, n, "category")
        themes: list[str] = []
        for t in split_list(r.get("themes")):
            tk = _use(plan, plan.themes, t, pin_sheet, n, "theme")
            if tk and tk not in themes:
                themes.append(tk)

        acquired, problem = parse_date(r.get("acquisition_date"))
        if problem:
            plan.issues.append(Issue("warning", pin_sheet, n, f"acquisition_date {problem}; left empty"))

        artist = None
        if a := text(r.get("artist")):
            artist = key(a)
            if artist not in plan.artists:
                plan.artists[artist] = ArtistRow(a)
                plan.issues.append(Issue("warning", pin_sheet, n, f"artist '{a}' isn't on the Artists tab; it will be created"))
            plan.artists[artist].used += 1

        location = None
        loc_name = text(r.get("location")) or text(r.get("city"))
        if loc_name:
            location = key(loc_name)
            if location not in plan.locations:
                plan.locations[location] = LocationRow(loc_name, text(r.get("city")), None, text(r.get("country")))
                plan.issues.append(Issue("warning", pin_sheet, n, f"location '{loc_name}' isn't on the Locations tab; it will be created"))
            plan.locations[location].used += 1

        event = None
        if e := text(r.get("event")):
            event = key(e)
            if event not in plan.events:
                plan.events[event] = EventRow(e)
                plan.issues.append(Issue("warning", pin_sheet, n, f"event '{e}' isn't on the Events tab; it will be created"))
            plan.events[event].used += 1

        display = None
        if d := text(r.get("display")):
            display = key(d)
            plan.displays.setdefault(display, Lookup(d)).used += 1

        plan.pins.append(
            PinRow(
                row=n, id=pid, name=name, description=text(r.get("description")), category=category,
                themes=themes, artist=artist, acquisition_date=acquired, location=location, event=event,
                display=display, notes=text(r.get("notes")), photos=photos,
            )
        )

    if rows and not photo_col:
        plan.issues.append(Issue("warning", pin_sheet, None, f"no photo column found (looked for: {', '.join(PHOTO_COLUMNS)})"))

    # Flag likely near-duplicates (typos, plurals, renamed tab rows) for a human to check.
    for label, target in (("category", plan.categories), ("theme", plan.themes)):
        for k, v in target.items():
            if not v.used:
                continue
            if label == "category" and not v.from_tab:
                plan.issues.append(Issue("warning", pin_sheet, None, f"category '{v.name}' isn't on the Categories tab; it will be created"))
            others = {o: x for o, x in target.items() if o != k and x.used}
            other = _similar(v.name, others)
            if other and key(other) > k:  # report each pair once
                plan.issues.append(Issue("warning", pin_sheet, None, f"{label}s '{v.name}' and '{other}' look like the same thing"))
        for k, variants in plan.case_variants.get(label, {}).items():
            if len(variants) > 1:
                plan.issues.append(Issue("warning", pin_sheet, None, f"{label} spelled {' / '.join(sorted(variants))}: merged as '{target[k].name if k in target else sorted(variants)[0]}'"))

    # Lookup rows nothing points at are usually leftovers from renaming (Badgers -> Badger).
    if not include_unused:
        for label, target in (("categories", plan.categories), ("themes", plan.themes)):
            unused = [k for k, v in target.items() if v.used == 0]
            plan.skipped_unused[label] = [target[k].name for k in unused]
            for k in unused:
                del target[k]
    return plan


def _with_ext(name: str) -> str:
    return name if Path(name).suffix.lower() in IMAGE_EXTS else f"{name}.jpg"


def _uuid(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def _match_location(plan: Plan, value: str | None) -> str | None:
    if not value:
        return None
    candidates = [value, re.sub(r"\s*\(.*?\)\s*", " ", value).strip()]
    candidates += [c.split(",")[0].strip() for c in candidates]
    for c in candidates:
        k = key(c)
        if k in plan.locations:
            return k
        for lk, loc in plan.locations.items():
            if loc.city and key(loc.city) == k and loc.name and key(loc.name) == key(loc.city):
                return lk
    return None


def _use(plan: Plan, target: dict[str, Lookup], name: str | None, sheet: str, row: int, kind: str) -> str | None:
    if not name:
        return None
    k = key(name)
    plan.case_variants.setdefault(kind, {}).setdefault(k, set()).add(name)
    entry = target.get(k)
    if entry is None:
        _check_len(plan, sheet, row, kind, name)
        entry = target[k] = Lookup(name)
    elif entry.name != name and not entry.from_tab and entry.name.islower() and not name.islower():
        entry.name = name  # prefer "Cat" over "cat" when both spellings are used
    entry.used += 1
    return k


# --------------------------------------------------------------------------- photos


def find_photos(plan: Plan, photo_dir: str | Path) -> dict[str, Path]:
    """Map each referenced file name to a file on disk (extension and case insensitive).
    Missing files are recorded as errors on the plan."""
    root = Path(photo_dir)
    if not root.is_dir():
        plan.issues.append(Issue("error", "photos", None, f"folder not found: {root}"))
        return {}
    by_stem: dict[str, Path] = {}
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            by_stem.setdefault(p.stem.casefold(), p)
    found: dict[str, Path] = {}
    for pin in plan.pins:
        for f in pin.photos:
            p = by_stem.get(Path(f).stem.casefold())
            if p is None:
                plan.issues.append(Issue("error", "Pins", pin.row, f"{pin.name}: photo file '{f}' not found in {root}"))
            else:
                found[f] = p
    referenced = {Path(f).stem.casefold() for pin in plan.pins for f in pin.photos}
    extra = sorted(p.name for s, p in by_stem.items() if s not in referenced)
    if extra:
        shown = ", ".join(extra[:10]) + (" …" if len(extra) > 10 else "")
        plan.issues.append(Issue("warning", "photos", None, f"{len(extra)} file(s) in the folder aren't on any pin: {shown}"))
    return found


def check_images(plan: Plan, files: dict[str, Path]) -> None:
    """Cheap readability check for the dry run (no decoding/resizing)."""
    from PIL import Image

    for name, path in files.items():
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception as e:  # noqa: BLE001
            plan.issues.append(Issue("error", "photos", None, f"{name} is not a readable image ({e.__class__.__name__})"))
