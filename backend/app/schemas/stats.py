from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class StatsSummary(BaseModel):
    total_pins: int
    added_this_month: int
    artists: int
    pins_without_artist: int
    categories_in_use: int
    themes_in_use: int
    displays: int
    pins_displayed: int
    unassigned_pins: int
    pins_needing_photo: int


class Bucket(BaseModel):
    id: UUID | None
    label: str
    count: int
    is_other: bool = False


class Distribution(BaseModel):
    by: Literal["category", "theme", "artist", "display"]
    total_pins: int
    sums_to_total: bool
    buckets: list[Bucket]


class StorageUsage(BaseModel):
    total_bytes: int
    object_count: int
    pin_photo_count: int


class RestoreOut(BaseModel):
    counts: dict[str, int]
    files_written: int
    files_already_present: int
    files_removed: int
    missing_media: int


class DeleteCollectionIn(BaseModel):
    confirm: str


class DeleteCollectionOut(BaseModel):
    pins_deleted: int
    files_deleted: int
