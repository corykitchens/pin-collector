"""Shared schema pieces."""

from datetime import date
from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

T = TypeVar("T")

# Trimmed, non-empty names.
Name200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Name100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Short100 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    detail: str
    code: str
    fields: dict[str, str] = {}


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Ref(APIModel):
    id: UUID
    name: str


class LocationRef(Ref):
    city: str | None = None
    country: str | None = None


class EventRef(Ref):
    start_date: date | None = None
    location: LocationRef | None = None


class DisplayRef(Ref):
    room: str | None = None


class UsageOut(BaseModel):
    pins: int
    events: int | None = None
    indirect_pins: int | None = None
    links: int | None = None


class MergeIn(BaseModel):
    into_id: UUID


class OrderIn(BaseModel):
    ids: list[UUID]
