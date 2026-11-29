"""Helpers shared by the lookup resources."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import APIError


def ensure_name_free(db: Session, model, name: str, label: str, exclude_id: uuid.UUID | None = None) -> None:
    """409 name_taken with the existing record, so inline creation can select it instead."""
    stmt = select(model).where(func.lower(model.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(model.id != exclude_id)
    existing = db.scalar(stmt)
    if existing is not None:
        raise APIError(
            409,
            "name_taken",
            f'{label} named "{existing.name}" already exists',
            fields={"name": "Already exists"},
            existing={"id": str(existing.id), "name": existing.name},
        )


def ensure_id_free(db: Session, model, obj_id: uuid.UUID | None, label: str) -> None:
    if obj_id is not None and db.get(model, obj_id) is not None:
        raise APIError(409, "already_exists", f"{label} with this id already exists", existing={"id": str(obj_id)})


def apply_changes(obj, changes: dict, fields: tuple[str, ...]) -> None:
    for field in fields:
        if field in changes:
            setattr(obj, field, changes[field])


def like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
