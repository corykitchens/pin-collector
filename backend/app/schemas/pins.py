"""Pin and photo schemas."""

from datetime import date, datetime, timedelta
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import APIModel, DisplayRef, ErrorBody, EventRef, LocationRef, Name200, Ref


def _not_future(v: date | None) -> date | None:
    # One day of slack so late-evening entries in US time zones never fail.
    if v is not None and v > date.today() + timedelta(days=1):
        raise ValueError("Acquisition date can't be in the future")
    return v


# ---------- responses ----------

class PhotoOut(APIModel):
    id: UUID
    thumb_url: str
    medium_url: str
    original_url: str
    is_primary: bool
    sort_order: int
    width: int | None
    height: int | None


class PinSummary(APIModel):
    id: UUID
    name: str
    artist: Ref | None
    category: Ref | None
    themes: list[Ref]
    primary_photo: PhotoOut | None
    acquisition_date: date | None
    created_at: datetime


class PinDetail(PinSummary):
    description: str | None
    personal_notes: str | None
    acquisition_location: LocationRef | None
    event: EventRef | None
    display_location: DisplayRef | None
    photos: list[PhotoOut]
    updated_at: datetime


# ---------- requests ----------

class PinCreate(BaseModel):
    id: UUID | None = Field(default=None, description="Optional client-generated id; makes retries safe")
    name: Name200
    description: str | None = None
    category_id: UUID | None = None
    artist_id: UUID | None = None
    theme_ids: list[UUID] = []
    acquisition_date: date | None = None
    acquisition_location_id: UUID | None = None
    event_id: UUID | None = None
    display_location_id: UUID | None = None
    personal_notes: str | None = None

    _date = field_validator("acquisition_date")(_not_future)


class PinUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; explicit null clears (except name)."""

    name: Name200 | None = None
    description: str | None = None
    category_id: UUID | None = None
    artist_id: UUID | None = None
    theme_ids: list[UUID] | None = None
    acquisition_date: date | None = None
    acquisition_location_id: UUID | None = None
    event_id: UUID | None = None
    display_location_id: UUID | None = None
    personal_notes: str | None = None

    _date = field_validator("acquisition_date")(_not_future)

    @model_validator(mode="after")
    def _name_not_null(self) -> "PinUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name can't be cleared")
        return self


class PinSort(str, Enum):
    recent = "recent"
    acquired = "acquired"
    name = "name"
    artist = "artist"
    category = "category"
    relevance = "relevance"


class PinFilters(BaseModel):
    """Gallery query. Reused by CSV export and bulk selection."""

    q: str | None = None
    category_id: list[UUID] = []
    theme_id: list[UUID] = []
    theme_match: Literal["any", "all"] = "any"
    artist_id: list[UUID] = []
    location_id: list[UUID] = []
    event_id: list[UUID] = []
    display_id: list[UUID] = []
    unassigned: bool = False
    no_artist: bool = False
    no_category: bool = False
    needs_photo: bool = False
    sort: PinSort | None = None  # default: relevance when q is set, otherwise recent
    page: int = Field(1, ge=1)
    page_size: int = Field(48, ge=1, le=100)


class PhotoPrimaryIn(BaseModel):
    is_primary: Literal[True]


class PhotoOrderIn(BaseModel):
    photo_ids: list[UUID]


# ---------- batch / bulk ----------

class BatchDefaults(BaseModel):
    event_id: UUID | None = None
    acquisition_location_id: UUID | None = None
    acquisition_date: date | None = None
    display_location_id: UUID | None = None
    category_id: UUID | None = None
    theme_ids: list[UUID] | None = None


class BatchRequest(BaseModel):
    defaults: BatchDefaults = BatchDefaults()
    items: list[dict] = Field(..., min_length=1, max_length=50)


class BatchResult(BaseModel):
    client_ref: str
    status: Literal["created", "already_created", "failed"]
    pin: PinSummary | None = None
    error: ErrorBody | None = None


class BatchResponse(BaseModel):
    results: list[BatchResult]
    created: int
    failed: int


class BulkChanges(BaseModel):
    artist_id: UUID | None = None
    category_id: UUID | None = None
    display_location_id: UUID | None = None
    event_id: UUID | None = None
    acquisition_location_id: UUID | None = None
    add_theme_ids: list[UUID] = []
    remove_theme_ids: list[UUID] = []


class BulkUpdateRequest(BaseModel):
    pin_ids: list[UUID] = Field(..., min_length=1, max_length=500)
    changes: BulkChanges


class BulkUpdateResponse(BaseModel):
    updated: int
