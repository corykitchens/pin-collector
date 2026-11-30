"""Artists, categories, themes, locations, events, displays."""

from datetime import date, datetime
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_validator

from app.schemas.common import APIModel, LocationRef, Name50, Name100, Name200, Short100


def _fields_set_name_guard(model: BaseModel, *required: str) -> None:
    for name in required:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name} can't be cleared")


# ---------- categories & themes ----------

class TermOut(APIModel):
    id: UUID
    name: str
    description: str | None
    pin_count: int = 0


class TermMergeOut(TermOut):
    moved_pins: int


class TermCreate(BaseModel):
    id: UUID | None = None
    name: Name100
    description: str | None = None


class TermUpdate(BaseModel):
    name: Name100 | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _guard(self) -> "TermUpdate":
        _fields_set_name_guard(self, "name")
        return self


# ---------- artists ----------

class ArtistLinkIn(BaseModel):
    label: Name50
    url: AnyHttpUrl

    @field_validator("url")
    @classmethod
    def _max_len(cls, v: AnyHttpUrl) -> AnyHttpUrl:
        if len(str(v)) > 500:
            raise ValueError("URL is too long")
        return v


class ArtistLinkOut(APIModel):
    id: UUID
    label: str
    url: str
    sort_order: int


class ArtistSummary(APIModel):
    id: UUID
    name: str
    profile_image_url: str | None = None
    pin_count: int = 0


class ArtistDetail(ArtistSummary):
    bio: str | None
    personal_notes: str | None
    links: list[ArtistLinkOut]
    created_at: datetime
    updated_at: datetime


class ArtistMergeOut(ArtistDetail):
    moved_pins: int


class ArtistCreate(BaseModel):
    id: UUID | None = None
    name: Name200
    bio: str | None = None
    personal_notes: str | None = None
    links: list[ArtistLinkIn] = []


class ArtistUpdate(BaseModel):
    name: Name200 | None = None
    bio: str | None = None
    personal_notes: str | None = None

    @model_validator(mode="after")
    def _guard(self) -> "ArtistUpdate":
        _fields_set_name_guard(self, "name")
        return self


# ---------- locations ----------

class LocationOut(APIModel):
    id: UUID
    name: str
    city: str | None
    region: str | None
    country: str | None
    description: str | None
    pin_count: int = 0
    event_count: int = 0


class LocationCreate(BaseModel):
    id: UUID | None = None
    name: Name200
    city: Short100 | None = None
    region: Short100 | None = None
    country: Short100 | None = None
    description: str | None = None


class LocationUpdate(BaseModel):
    name: Name200 | None = None
    city: Short100 | None = None
    region: Short100 | None = None
    country: Short100 | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _guard(self) -> "LocationUpdate":
        _fields_set_name_guard(self, "name")
        return self


# ---------- events ----------

class EventOut(APIModel):
    id: UUID
    name: str
    start_date: date | None
    end_date: date | None
    description: str | None
    location: LocationRef | None
    pin_count: int = 0


class _EventDates(BaseModel):
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date is not None:
            if self.start_date is None:
                raise ValueError("end_date requires start_date")
            if self.end_date < self.start_date:
                raise ValueError("end_date can't be before start_date")
        return self


class EventCreate(_EventDates):
    id: UUID | None = None
    name: Name200
    location_id: UUID | None = None
    description: str | None = None


class EventUpdate(BaseModel):
    name: Name200 | None = None
    location_id: UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _guard(self) -> "EventUpdate":
        _fields_set_name_guard(self, "name")
        return self


# ---------- display locations ----------

class DisplayOut(APIModel):
    id: UUID
    name: str
    type: str
    room: str | None
    description: str | None
    photo_url: str | None = None
    sort_order: int
    pin_count: int = 0


class DisplayList(BaseModel):
    items: list[DisplayOut]
    unassigned_count: int


class DisplayCreate(BaseModel):
    id: UUID | None = None
    name: Name200
    type: Name50
    room: Short100 | None = None
    description: str | None = None


class DisplayUpdate(BaseModel):
    name: Name200 | None = None
    type: Name50 | None = None
    room: Short100 | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _guard(self) -> "DisplayUpdate":
        _fields_set_name_guard(self, "name", "type")
        return self


class DisplayOrderIn(BaseModel):
    display_ids: list[UUID] = Field(..., min_length=1)
