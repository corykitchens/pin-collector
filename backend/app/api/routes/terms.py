"""Categories and themes share one implementation."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.api.deps import DB
from app.core.errors import not_found
from app.models import Category, Pin, Theme, pin_themes
from app.schemas.common import MergeIn, Page, UsageOut
from app.schemas.lookups import TermCreate, TermMergeOut, TermOut, TermUpdate
from app.services import merge as merging
from app.services.lookups import apply_changes, ensure_id_free, ensure_name_free, like


def _make_router(model, label: str, prefix: str, count_col, join_on, merge_fn) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[prefix.strip("/")])
    pin_count = func.count(func.distinct(count_col)).label("pin_count")

    def _with_count(stmt):
        return stmt.add_columns(pin_count).outerjoin(join_on[0], join_on[1]).group_by(model.id)

    def _out(obj, count: int) -> TermOut:
        return TermOut(id=obj.id, name=obj.name, description=obj.description, pin_count=count)

    def _get_out(db: DB, obj_id: uuid.UUID) -> TermOut:
        row = db.execute(_with_count(select(model).where(model.id == obj_id))).first()
        if row is None:
            raise not_found(label)
        return _out(row[0], row[1])

    @router.get("", response_model=Page[TermOut], name=f"list_{prefix.strip('/')}")
    def list_terms(
        db: DB,
        q: str | None = None,
        sort: Literal["name", "pin_count"] = "name",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=500)] = 200,
    ) -> Page[TermOut]:
        base = select(model)
        if q:
            base = base.where(model.name.ilike(like(q.strip()), escape="\\"))
        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        order = (pin_count.desc(), func.lower(model.name)) if sort == "pin_count" else (func.lower(model.name),)
        rows = db.execute(_with_count(base).order_by(*order).limit(page_size).offset((page - 1) * page_size))
        return Page(items=[_out(o, c) for o, c in rows], total=total, page=page, page_size=page_size)

    @router.get("/{obj_id}", response_model=TermOut, name=f"read_{prefix.strip('/')}")
    def read_term(obj_id: uuid.UUID, db: DB) -> TermOut:
        return _get_out(db, obj_id)

    @router.post("", response_model=TermOut, status_code=status.HTTP_201_CREATED, name=f"create_{prefix.strip('/')}")
    def create_term(body: TermCreate, db: DB) -> TermOut:
        ensure_id_free(db, model, body.id, label)
        ensure_name_free(db, model, body.name, label)
        obj = model(name=body.name, description=body.description)
        if body.id:
            obj.id = body.id
        db.add(obj)
        db.commit()
        return _out(obj, 0)

    @router.patch("/{obj_id}", response_model=TermOut, name=f"update_{prefix.strip('/')}")
    def update_term(obj_id: uuid.UUID, body: TermUpdate, db: DB) -> TermOut:
        obj = db.get(model, obj_id)
        if obj is None:
            raise not_found(label)
        changes = body.model_dump(exclude_unset=True)
        if "name" in changes:
            ensure_name_free(db, model, changes["name"], label, exclude_id=obj_id)
        apply_changes(obj, changes, ("name", "description"))
        db.commit()
        return _get_out(db, obj_id)

    @router.delete("/{obj_id}", status_code=status.HTTP_204_NO_CONTENT, name=f"delete_{prefix.strip('/')}")
    def delete_term(obj_id: uuid.UUID, db: DB) -> None:
        obj = db.get(model, obj_id)
        if obj is None:
            raise not_found(label)
        db.delete(obj)  # DB rules: pins.category_id SET NULL / pin_themes CASCADE
        db.commit()

    @router.get("/{obj_id}/usage", response_model=UsageOut, name=f"usage_{prefix.strip('/')}")
    def usage(obj_id: uuid.UUID, db: DB) -> UsageOut:
        return UsageOut(pins=_get_out(db, obj_id).pin_count)

    @router.post("/{obj_id}/merge", response_model=TermMergeOut, name=f"merge_{prefix.strip('/')}")
    def merge(obj_id: uuid.UUID, body: MergeIn, db: DB) -> TermMergeOut:
        """Move every pin to into_id, fill its empty description, delete this one."""
        moved = merge_fn(db, obj_id, body.into_id)
        return TermMergeOut(**_get_out(db, body.into_id).model_dump(), moved_pins=moved)

    return router


categories_router = _make_router(
    Category, "Category", "/categories", Pin.id, (Pin, Pin.category_id == Category.id), merging.merge_category
)
themes_router = _make_router(
    Theme, "Theme", "/themes", pin_themes.c.pin_id, (pin_themes, pin_themes.c.theme_id == Theme.id),
    merging.merge_theme,
)
