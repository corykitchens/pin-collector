from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from sqlalchemy import distinct, exists, func, select

from app.api.deps import DB
from app.models import Artist, Category, DisplayLocation, Pin, PinPhoto, Theme, pin_themes
from app.schemas.stats import Bucket, Distribution, StatsSummary

router = APIRouter(prefix="/stats", tags=["stats"])

EMPTY_LABEL = {"category": "No category", "artist": "No artist", "display": "Unassigned"}


def _count(db: DB, *where) -> int:
    return db.scalar(select(func.count()).select_from(Pin).where(*where)) or 0


@router.get("/summary", response_model=StatsSummary)
def summary(db: DB) -> StatsSummary:
    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = _count(db)
    unassigned = _count(db, Pin.display_location_id.is_(None))
    return StatsSummary(
        total_pins=total,
        added_this_month=_count(db, Pin.created_at >= month_start),
        artists=db.scalar(select(func.count(distinct(Pin.artist_id))).where(Pin.artist_id.is_not(None))) or 0,
        pins_without_artist=_count(db, Pin.artist_id.is_(None)),
        categories_in_use=db.scalar(select(func.count(distinct(Pin.category_id))).where(Pin.category_id.is_not(None))) or 0,
        themes_in_use=db.scalar(select(func.count(distinct(pin_themes.c.theme_id)))) or 0,
        displays=db.scalar(select(func.count()).select_from(DisplayLocation)) or 0,
        pins_displayed=total - unassigned,
        unassigned_pins=unassigned,
        pins_needing_photo=_count(db, ~exists().where(PinPhoto.pin_id == Pin.id)),
    )


@router.get("/distribution", response_model=Distribution)
def distribution(
    db: DB,
    by: Literal["category", "theme", "artist", "display"],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> Distribution:
    total = _count(db)
    rows: list[tuple] = []
    if by == "theme":
        rows = db.execute(
            select(Theme.id, Theme.name, func.count(pin_themes.c.pin_id))
            .join(pin_themes, pin_themes.c.theme_id == Theme.id)
            .group_by(Theme.id)
        ).all()
    else:
        model, fk = {
            "category": (Category, Pin.category_id),
            "artist": (Artist, Pin.artist_id),
            "display": (DisplayLocation, Pin.display_location_id),
        }[by]
        rows = db.execute(
            select(model.id, model.name, func.count(Pin.id)).join(Pin, fk == model.id).group_by(model.id)
        ).all()
        empty = _count(db, fk.is_(None))
        if empty:
            rows.append((None, EMPTY_LABEL[by], empty))

    rows.sort(key=lambda r: (-r[2], (r[1] or "").lower()))
    buckets = [Bucket(id=r[0], label=r[1], count=r[2]) for r in rows[:limit]]
    rest = rows[limit:]
    if rest:
        buckets.append(Bucket(id=None, label="Other", count=sum(r[2] for r in rest), is_other=True))
    return Distribution(by=by, total_pins=total, sums_to_total=by != "theme", buckets=buckets)
