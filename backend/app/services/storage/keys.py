from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from app.services.artifacts import safe_name

CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
    "mp4": "video/mp4",
    "webm": "video/webm",
    "mov": "video/quicktime",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "ogg": "audio/ogg",
    "json": "application/json",
}


def guess_content_type(name: str, fallback: str = "application/octet-stream") -> str:
    ext = Path(name).suffix.lstrip(".").lower()
    return CONTENT_TYPES.get(ext, fallback)


def artifact_key(project_id: str, kind: str, filename: str) -> str:
    name = Path(filename).name or "artifact.bin"
    stem = safe_name(Path(name).stem)
    ext = Path(name).suffix.lstrip(".").lower() or "bin"
    kind = safe_name(kind or "file")
    project_id = safe_name(project_id or "shared", limit=80)
    return f"projects/{project_id}/{kind}/{uuid4().hex[:12]}_{stem}.{ext}"
