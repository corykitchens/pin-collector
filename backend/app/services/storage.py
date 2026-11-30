"""Image file storage: local disk (development) or S3-compatible (Cloudflare R2 in production).

Keys are built from IDs only, e.g. pins/{pin_id}/{photo_id}/original.jpg
"""

import mimetypes
import shutil
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import Settings, get_settings

CHUNK = 64 * 1024
ALLOWED_PREFIXES = ("pins/", "artists/", "displays/")


class StorageError(Exception):
    pass


@dataclass
class StoredObject:
    chunks: Iterator[bytes]
    content_type: str
    size: int | None


def validate_key(key: str) -> str:
    if (
        not key.startswith(ALLOWED_PREFIXES)
        or ".." in key.split("/")
        or key.startswith("/")
        or "\\" in key
    ):
        raise StorageError(f"Invalid storage key: {key!r}")
    return key


def guess_type(key: str) -> str:
    return mimetypes.guess_type(key)[0] or "application/octet-stream"


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def open(self, key: str) -> StoredObject | None: ...
    def delete_many(self, keys: Iterable[str]) -> None: ...
    def usage(self) -> tuple[int, int]: ...  # (total_bytes, object_count)
    def list_keys(self) -> set[str]: ...  # every stored key under ALLOWED_PREFIXES


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / validate_key(key)).resolve()
        if self.root not in p.parents:
            raise StorageError(f"Key escapes storage root: {key!r}")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)

    def open(self, key: str) -> StoredObject | None:
        p = self._path(key)
        if not p.is_file():
            return None

        def _iter() -> Iterator[bytes]:
            with p.open("rb") as f:
                while chunk := f.read(CHUNK):
                    yield chunk

        return StoredObject(_iter(), guess_type(key), p.stat().st_size)

    def delete_many(self, keys: Iterable[str]) -> None:
        for key in keys:
            p = self._path(key)
            p.unlink(missing_ok=True)
            # tidy empty parent folders up to the root
            parent = p.parent
            while parent != self.root and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent

    def usage(self) -> tuple[int, int]:
        total = count = 0
        for f in self.root.rglob("*"):
            if f.is_file():
                total += f.stat().st_size
                count += 1
        return total, count

    def list_keys(self) -> set[str]:
        keys = set()
        for prefix in ALLOWED_PREFIXES:
            base = self.root / prefix.rstrip("/")
            if base.is_dir():
                for f in base.rglob("*"):
                    if f.is_file() and not f.name.endswith(".tmp"):
                        keys.add(f.relative_to(self.root).as_posix())
        return keys

    def wipe(self) -> None:
        for child in self.root.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        import boto3  # imported lazily so local development doesn't need credentials

        secret = settings.s3_secret_access_key.get_secret_value() if settings.s3_secret_access_key else None
        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=secret,
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=validate_key(key), Body=data, ContentType=content_type)

    def open(self, key: str) -> StoredObject | None:
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=validate_key(key))
        except self.client.exceptions.NoSuchKey:
            return None
        body = obj["Body"]
        return StoredObject(
            body.iter_chunks(CHUNK),
            obj.get("ContentType") or guess_type(key),
            obj.get("ContentLength"),
        )

    def delete_many(self, keys: Iterable[str]) -> None:
        batch = [{"Key": validate_key(k)} for k in keys]
        for i in range(0, len(batch), 1000):
            self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": batch[i : i + 1000], "Quiet": True})

    def usage(self) -> tuple[int, int]:
        total = count = 0
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket):
            for obj in page.get("Contents", []):
                total += obj["Size"]
                count += 1
        return total, count


    def list_keys(self) -> set[str]:
        keys = set()
        paginator = self.client.get_paginator("list_objects_v2")
        for prefix in ALLOWED_PREFIXES:
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                keys.update(obj["Key"] for obj in page.get("Contents", []))
        return keys


@lru_cache
def get_storage() -> Storage:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return LocalStorage(settings.media_root)


def media_url(key: str | None) -> str | None:
    return f"/api/media/{key}" if key else None
