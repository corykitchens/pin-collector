"""Application settings, read from environment variables (and .env locally).

The same container image runs everywhere; only these values change.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"

    # Render provides postgres://... ; normalised to the psycopg 3 driver below.
    database_url: str

    # Used for the CSRF Origin check, e.g. https://pins.example.com
    public_origin: str = "http://localhost:5173"

    # Image storage
    storage_backend: Literal["local", "s3"] = "local"
    media_root: Path = Path("media")
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None  # Cloudflare R2: https://<account_id>.r2.cloudflarestorage.com
    s3_region: str = "auto"  # R2 uses "auto"
    s3_access_key_id: str | None = None
    s3_secret_access_key: SecretStr | None = None

    # Limits
    max_upload_bytes: int = 15 * 1024 * 1024
    max_image_edge: int = 2560  # server-side cap (browser also resizes before upload)
    max_restore_bytes: int = 10 * 1024**3  # backup zip, unpacked

    # Sessions
    session_days: int = 30
    session_touch_minutes: int = 60

    # Built frontend (copied into the image by the root Dockerfile)
    static_dir: Path = Path("static")

    @field_validator("database_url")
    @classmethod
    def _normalise_db_url(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("public_origin")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def _check_storage(self) -> "Settings":
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production

    @property
    def cookie_name(self) -> str:
        # __Host- prefix requires Secure + Path=/ + no Domain: production only.
        return "__Host-pin_session" if self.is_production else "pin_session"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
