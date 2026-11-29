from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., max_length=1024)


class MeOut(BaseModel):
    email: str


class ChangePasswordIn(BaseModel):
    current_password: str = Field(..., max_length=1024)
    new_password: str = Field(..., min_length=12, max_length=1024)


class SessionOut(BaseModel):
    id: UUID
    device: str
    created_at: datetime
    last_seen_at: datetime
    current: bool
