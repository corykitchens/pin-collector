import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB
from app.core.errors import APIError, not_found
from app.models import Artist, ArtistLink, Pin
from app.schemas.common import MergeIn, Page, UsageOut
from app.schemas.lookups import (
    ArtistCreate,
    ArtistDetail,
    ArtistLinkIn,
    ArtistLinkOut,
    ArtistMergeOut,
    ArtistSummary,
    ArtistUpdate,
)
from app.services.merge import merge_artist as _merge_artist
from app.services.lookups import apply_changes, ensure_id_free, ensure_name_free, like
from app.services.storage import get_storage, media_url

router = APIRouter(prefix="/artists", tags=["artists"])

PIN_COUNT = func.count(Pin.id).label("pin_count")


def _counted(stmt):
    return stmt.add_columns(PIN_COUNT).outerjoin(Pin, Pin.artist_id == Artist.id).group_by(Artist.id)


def _summary(a: Artist, count: int) -> ArtistSummary:
    return ArtistSummary(id=a.id, name=a.name, profile_image_url=media_url(a.profile_image_key), pin_count=count)


def _detail(db: DB, artist_id: uuid.UUID) -> ArtistDetail:
    row = db.execute(
        _counted(select(Artist).where(Artist.id == artist_id).options(selectinload(Artist.links)))
    ).first()
    if row is None:
        raise not_found("Artist")
    a, count = row
    return ArtistDetail(
        **_summary(a, count).model_dump(),
        bio=a.bio,
        personal_notes=a.personal_notes,
        links=[ArtistLinkOut.model_validate(link) for link in a.links],
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


def _set_links(artist: Artist, links: list[ArtistLinkIn]) -> None:
    seen: set[str] = set()
    artist.links = []
    for position, link in enumerate(links):
        url = str(link.url)
        if url in seen:
            continue
        seen.add(url)
        artist.links.append(ArtistLink(label=link.label, url=url, sort_order=position))


@router.get("", response_model=Page[ArtistSummary])
def list_artists(
    db: DB,
    q: str | None = None,
    sort: Literal["name", "pin_count"] = "name",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> Page[ArtistSummary]:
    base = select(Artist)
    if q:
        base = base.where(Artist.name.ilike(like(q.strip()), escape="\\"))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = (PIN_COUNT.desc(), func.lower(Artist.name)) if sort == "pin_count" else (func.lower(Artist.name),)
    rows = db.execute(_counted(base).order_by(*order).limit(page_size).offset((page - 1) * page_size))
    return Page(items=[_summary(a, c) for a, c in rows], total=total, page=page, page_size=page_size)


@router.get("/{artist_id}", response_model=ArtistDetail)
def read_artist(artist_id: uuid.UUID, db: DB) -> ArtistDetail:
    return _detail(db, artist_id)


@router.post("", response_model=ArtistDetail, status_code=status.HTTP_201_CREATED)
def create_artist(body: ArtistCreate, db: DB) -> ArtistDetail:
    ensure_id_free(db, Artist, body.id, "Artist")
    ensure_name_free(db, Artist, body.name, "An artist")
    artist = Artist(name=body.name, bio=body.bio, personal_notes=body.personal_notes)
    if body.id:
        artist.id = body.id
    _set_links(artist, body.links)
    db.add(artist)
    db.commit()
    return _detail(db, artist.id)


@router.patch("/{artist_id}", response_model=ArtistDetail)
def update_artist(artist_id: uuid.UUID, body: ArtistUpdate, db: DB) -> ArtistDetail:
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise not_found("Artist")
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        ensure_name_free(db, Artist, changes["name"], "An artist", exclude_id=artist_id)
    apply_changes(artist, changes, ("name", "bio", "personal_notes"))
    db.commit()
    return _detail(db, artist_id)


@router.put("/{artist_id}/links", response_model=list[ArtistLinkOut])
def replace_links(artist_id: uuid.UUID, body: list[ArtistLinkIn], db: DB) -> list[ArtistLinkOut]:
    artist = db.scalar(select(Artist).where(Artist.id == artist_id).options(selectinload(Artist.links)))
    if artist is None:
        raise not_found("Artist")
    db.execute(delete(ArtistLink).where(ArtistLink.artist_id == artist_id))
    db.expire(artist, ["links"])
    _set_links(artist, body)
    db.commit()
    return [ArtistLinkOut.model_validate(link) for link in artist.links]


@router.delete("/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_artist(artist_id: uuid.UUID, db: DB) -> None:
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise not_found("Artist")
    db.delete(artist)  # pins.artist_id SET NULL; links CASCADE
    db.commit()


@router.get("/{artist_id}/usage", response_model=UsageOut)
def artist_usage(artist_id: uuid.UUID, db: DB) -> UsageOut:
    if db.get(Artist, artist_id) is None:
        raise not_found("Artist")
    pins = db.scalar(select(func.count()).select_from(Pin).where(Pin.artist_id == artist_id)) or 0
    links = db.scalar(select(func.count()).select_from(ArtistLink).where(ArtistLink.artist_id == artist_id)) or 0
    return UsageOut(pins=pins, links=links)


@router.post("/{artist_id}/merge", response_model=ArtistMergeOut)
def merge_artist(artist_id: uuid.UUID, body: MergeIn, db: DB, background: BackgroundTasks) -> ArtistMergeOut:
    """Move pins and links (skipping duplicate URLs) to into_id, fill its empty bio/notes,
    delete this artist."""
    moved, orphaned = _merge_artist(db, artist_id, body.into_id)
    if orphaned:
        background.add_task(get_storage().delete_many, orphaned)
    return ArtistMergeOut(**_detail(db, body.into_id).model_dump(), moved_pins=moved)


@router.put("/{artist_id}/avatar", response_model=ArtistDetail)
def upload_avatar(artist_id: uuid.UUID, db: DB) -> ArtistDetail:
    """TODO: reuse the image pipeline; store at artists/{id}/{uuid}/original.<ext>."""
    raise APIError(501, "not_implemented", "Avatar upload is not implemented yet")
