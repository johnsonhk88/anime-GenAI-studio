from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.services.storage.keys import guess_content_type
from app.services.storage.store import StorageError, StoredObject, media_url, normalize_key


class LocalStore:
    def __init__(self, root: Path | None = None):
        settings = get_settings()
        root = root or Path(settings.output_dir)
        if not root.is_absolute():
            root = Path.cwd() / root
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        key = normalize_key(key)
        path = (self.root / key).resolve()
        root = self.root.resolve()
        if path != root and root not in path.parents:
            raise StorageError("invalid storage key")
        return path

    def put(self, key: str, data: bytes, content_type: str = "") -> StoredObject:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        ctype = content_type or guess_content_type(key)
        return StoredObject(key=normalize_key(key), content_type=ctype, size=len(data), url=media_url(key))

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        try:
            return self._path(key).is_file()
        except StorageError:
            return False

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.is_file():
            path.unlink()

    def delete_prefix(self, prefix: str) -> None:
        import shutil

        path = self._path(prefix)
        if path.is_dir():
            shutil.rmtree(path)
        elif path.is_file():
            path.unlink()

    def url(self, key: str) -> str:
        return media_url(key)

    def stat(self, key: str) -> StoredObject:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return StoredObject(
            key=normalize_key(key),
            content_type=guess_content_type(key),
            size=path.stat().st_size,
            url=media_url(key),
        )

    def local_path(self, key: str) -> Path | None:
        path = self._path(key)
        return path if path.is_file() else None
