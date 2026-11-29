"""Acquisition locations and events."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import joinedload

from app.api.deps import DB
from app.core.errors import invalid_field, not_found
from app.models import Event, Location, Pin
from app.schemas.common import Page, UsageOut
from app.schemas.lookups import (
    EventCreate,
    EventOut,
    EventUpdate,
    LocationCreate,
    LocationOut,
    LocationUpdate,
)
from app.services.lookups import apply_changes, ensure_id_free, like
from app.services.serializers import location_ref

locations_router = APIRouter(prefix="/locations", tags=["locations"])
events_router = APIRouter(prefix="/events", tags=["events"])

LOCATION_FIELDS = ("name", "city", "region", "country", "description")
EVENT_FIELDS = ("name", "location_id", "start_date", "end_date", "description")


# ---------- locations ----------

def _location_counts(db: DB, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    if not ids:
        return {}
    pins = dict(
        db.execute(
            select(Pin.acquisition_location_id, func.count())
            .where(Pin.acquisition_location_id.in_(ids))
            .group_by(Pin.acquisition_location_id)
        ).all()
    )
    events = dict(
        db.execute(
            select(Event.location_id, func.count()).where(Event.location_id.in_(ids)).group_by(Event.location_id)
        ).all()
    )
    return {i: (pins.get(i, 0), events.get(i, 0)) for i in ids}


def _location_out(loc: Location, counts: tuple[int, int]) -> LocationOut:
    return LocationOut(
        id=loc.id, name=loc.name, city=loc.city, region=loc.region, country=loc.country,
        description=loc.description, pin_count=counts[0], event_count=counts[1],
    )


def _get_location_out(db: DB, location_id: uuid.UUID) -> LocationOut:
    loc = db.get(Location, location_id)
    if loc is None:
        raise not_found("Location")
    return _location_out(loc, _location_counts(db, [loc.id])[loc.id])


@locations_router.get("", response_model=Page[LocationOut])
def list_locations(
    db: DB,
    q: str | None = None,
    sort: Literal["name", "pin_count"] = "name",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> Page[LocationOut]:
    stmt = select(Location)
    if q:
        p = like(q.strip())
        stmt = stmt.where(Location.name.ilike(p, escape="\\") | Location.city.ilike(p, escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if sort == "pin_count":
        count = select(func.count()).where(Pin.acquisition_location_id == Location.id).scalar_subquery()
        stmt = stmt.order_by(count.desc(), func.lower(Location.name))
    else:
        stmt = stmt.order_by(func.lower(Location.name), func.lower(Location.city))
    locs = db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    counts = _location_counts(db, [loc.id for loc in locs])
    return Page(items=[_location_out(loc, counts[loc.id]) for loc in locs], total=total, page=page, page_size=page_size)


@locations_router.get("/countries", response_model=list[str])
def list_countries(db: DB) -> list[str]:
    rows = db.scalars(select(distinct(Location.country)).where(Location.country.is_not(None))).all()
    countries = sorted({c.strip() for c in rows if c and c.strip()}, key=str.lower)
    if "United States" in countries:
        countries.remove("United States")
    return ["United States", *countries]


@locations_router.get("/{location_id}", response_model=LocationOut)
def read_location(location_id: uuid.UUID, db: DB) -> LocationOut:
    return _get_location_out(db, location_id)


@locations_router.post("", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
def create_location(body: LocationCreate, db: DB) -> LocationOut:
    ensure_id_free(db, Location, body.id, "Location")
    loc = Location(**body.model_dump(include=set(LOCATION_FIELDS)))
    if body.id:
        loc.id = body.id
    db.add(loc)
    db.commit()
    return _location_out(loc, (0, 0))


@locations_router.patch("/{location_id}", response_model=LocationOut)
def update_location(location_id: uuid.UUID, body: LocationUpdate, db: DB) -> LocationOut:
    loc = db.get(Location, location_id)
    if loc is None:
        raise not_found("Location")
    apply_changes(loc, body.model_dump(exclude_unset=True), LOCATION_FIELDS)
    db.commit()
    return _get_location_out(db, location_id)


@locations_router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: uuid.UUID, db: DB) -> None:
    loc = db.get(Location, location_id)
    if loc is None:
        raise not_found("Location")
    db.delete(loc)  # pins.acquisition_location_id and events.location_id SET NULL
    db.commit()


@locations_router.get("/{location_id}/usage", response_model=UsageOut)
def location_usage(location_id: uuid.UUID, db: DB) -> UsageOut:
    out = _get_location_out(db, location_id)
    # Pins located only through one of this location's events.
    indirect = db.scalar(
        select(func.count())
        .select_from(Pin)
        .join(Event, Pin.event_id == Event.id)
        .where(and_(Event.location_id == location_id, Pin.acquisition_location_id.is_(None)))
    ) or 0
    return UsageOut(pins=out.pin_count, events=out.event_count, indirect_pins=indirect)


# ---------- events ----------

def _event_out(ev: Event, pin_count: int) -> EventOut:
    return EventOut(
        id=ev.id, name=ev.name, start_date=ev.start_date, end_date=ev.end_date,
        description=ev.description, location=location_ref(ev.location), pin_count=pin_count,
    )


def _event_pin_count(db: DB, event_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Pin).where(Pin.event_id == event_id)) or 0


def _get_event(db: DB, event_id: uuid.UUID) -> Event:
    ev = db.scalar(select(Event).where(Event.id == event_id).options(joinedload(Event.location)))
    if ev is None:
        raise not_found("Event")
    return ev


def _check_location(db: DB, location_id: uuid.UUID | None) -> None:
    if location_id is not None and db.get(Location, location_id) is None:
        raise invalid_field("location_id", "Location not found")


@events_router.get("", response_model=Page[EventOut])
def list_events(
    db: DB,
    q: str | None = None,
    sort: Literal["start_date", "name", "pin_count"] = "start_date",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> Page[EventOut]:
    stmt = select(Event)
    if q:
        stmt = stmt.where(Event.name.ilike(like(q.strip()), escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    count = select(func.count()).where(Pin.event_id == Event.id).scalar_subquery()
    if sort == "name":
        stmt = stmt.order_by(func.lower(Event.name))
    elif sort == "pin_count":
        stmt = stmt.order_by(count.desc(), func.lower(Event.name))
    else:
        stmt = stmt.order_by(Event.start_date.desc().nulls_last(), func.lower(Event.name))
    rows = db.execute(
        stmt.add_columns(count).options(joinedload(Event.location)).limit(page_size).offset((page - 1) * page_size)
    ).all()
    return Page(items=[_event_out(ev, c) for ev, c in rows], total=total, page=page, page_size=page_size)


@events_router.get("/{event_id}", response_model=EventOut)
def read_event(event_id: uuid.UUID, db: DB) -> EventOut:
    return _event_out(_get_event(db, event_id), _event_pin_count(db, event_id))


@events_router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(body: EventCreate, db: DB) -> EventOut:
    ensure_id_free(db, Event, body.id, "Event")
    _check_location(db, body.location_id)
    ev = Event(**body.model_dump(include=set(EVENT_FIELDS)))
    if body.id:
        ev.id = body.id
    db.add(ev)
    db.commit()
    return _event_out(_get_event(db, ev.id), 0)


@events_router.patch("/{event_id}", response_model=EventOut)
def update_event(event_id: uuid.UUID, body: EventUpdate, db: DB) -> EventOut:
    ev = _get_event(db, event_id)
    changes = body.model_dump(exclude_unset=True)
    if "location_id" in changes:
        _check_location(db, changes["location_id"])
    apply_changes(ev, changes, EVENT_FIELDS)
    if ev.end_date is not None and (ev.start_date is None or ev.end_date < ev.start_date):
        db.rollback()
        raise invalid_field("end_date", "End date can't be before the start date")
    db.commit()
    db.expire_all()
    return _event_out(_get_event(db, event_id), _event_pin_count(db, event_id))


@events_router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: uuid.UUID, db: DB) -> None:
    ev = db.get(Event, event_id)
    if ev is None:
        raise not_found("Event")
    db.delete(ev)  # pins.event_id SET NULL
    db.commit()


@events_router.get("/{event_id}/usage", response_model=UsageOut)
def event_usage(event_id: uuid.UUID, db: DB) -> UsageOut:
    _get_event(db, event_id)
    return UsageOut(pins=_event_pin_count(db, event_id))

