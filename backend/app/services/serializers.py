"""ORM -> response schema conversion (keeps URL building in one place)."""

from app.models import Event, Location, Pin, PinPhoto
from app.schemas.common import DisplayRef, EventRef, LocationRef, Ref
from app.schemas.pins import PhotoOut, PinDetail, PinSummary
from app.services.images import derivative_keys
from app.services.storage import media_url


def photo_out(photo: PinPhoto) -> PhotoOut:
    original, thumb, medium = derivative_keys(photo.storage_key)
    return PhotoOut(
        id=photo.id,
        thumb_url=media_url(thumb),  # type: ignore[arg-type]
        medium_url=media_url(medium),  # type: ignore[arg-type]
        original_url=media_url(original),  # type: ignore[arg-type]
        is_primary=photo.is_primary,
        sort_order=photo.sort_order,
        width=photo.width,
        height=photo.height,
    )


def location_ref(loc: Location | None) -> LocationRef | None:
    return LocationRef(id=loc.id, name=loc.name, city=loc.city, country=loc.country) if loc else None


def event_ref(ev: Event | None) -> EventRef | None:
    if ev is None:
        return None
    return EventRef(id=ev.id, name=ev.name, start_date=ev.start_date, location=location_ref(ev.location))


def _ref(obj) -> Ref | None:
    return Ref(id=obj.id, name=obj.name) if obj is not None else None


def pin_summary(pin: Pin) -> PinSummary:
    primary = next((p for p in pin.photos if p.is_primary), pin.photos[0] if pin.photos else None)
    return PinSummary(
        id=pin.id,
        name=pin.name,
        artist=_ref(pin.artist),
        category=_ref(pin.category),
        themes=[Ref(id=t.id, name=t.name) for t in pin.themes],
        primary_photo=photo_out(primary) if primary else None,
        acquisition_date=pin.acquisition_date,
        created_at=pin.created_at,
    )


def pin_detail(pin: Pin) -> PinDetail:
    summary = pin_summary(pin)
    display = pin.display_location
    return PinDetail(
        **summary.model_dump(),
        description=pin.description,
        personal_notes=pin.personal_notes,
        acquisition_location=location_ref(pin.acquisition_location),
        event=event_ref(pin.event),
        display_location=DisplayRef(id=display.id, name=display.name, room=display.room) if display else None,
        photos=[photo_out(p) for p in pin.photos],
        updated_at=pin.updated_at,
    )
