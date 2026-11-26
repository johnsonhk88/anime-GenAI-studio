from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings
from app.services.storage.keys import guess_content_type

_store = None


class StorageError(Exception):
    pass


@dataclass
class StoredObject:
    key: str
    content_type: str
    size: int
    url: str


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> StoredObject: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None: ...

    def url(self, key: str) -> str: ...

    def stat(self, key: str) -> StoredObject: ...

    def local_path(self, key: str) -> Path | None: ...


def normalize_key(key: str) -> str:
    raw = (key or "").strip().lstrip("/")
    if not raw:
        raise StorageError("empty storage key")
    parts = Path(raw).parts
    if any(part in ("..", "") for part in parts):
        raise StorageError("invalid storage key")
    if Path(raw).is_absolute():
        raise StorageError("invalid storage key")
    return "/".join(parts)


def media_url(key: str | None) -> str:
    if not key:
        return ""
    value = str(key).strip()
    if value.startswith(("http://", "https://", "/api/media/")):
        return value
    try:
        return "/api/media/" + normalize_key(value)
    except StorageError:
        return ""


def reset_store() -> None:
    global _store
    _store = None


def get_store() -> ObjectStore:
    global _store
    if _store is None:
        settings = get_settings()
        if settings.storage_backend == "s3":
            from app.services.storage.s3 import S3Store

            _store = S3Store()
        else:
            from app.services.storage.local import LocalStore

            _store = LocalStore()
    return _store
