from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.services.storage.keys import guess_content_type
from app.services.storage.store import StorageError, get_store, normalize_key

router = APIRouter()
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


@router.get("/api/media/{key:path}")
def get_media(key: str, request: Request):
    try:
        key = normalize_key(key)
    except StorageError as exc:
        raise HTTPException(400, str(exc)) from exc
    store = get_store()
    if not store.exists(key):
        raise HTTPException(404, "media not found")
    data = store.get(key)
    content_type = guess_content_type(key)
    try:
        content_type = store.stat(key).content_type or content_type
    except Exception:
        pass
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, max-age=3600",
        "Content-Disposition": f'inline; filename="{key.rsplit("/", 1)[-1]}"',
    }
    range_header = request.headers.get("range")
    if range_header:
        match = _RANGE.fullmatch(range_header.strip())
        if not match:
            raise HTTPException(416, "invalid range")
        start_s, end_s = match.groups()
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else len(data) - 1
        end = min(end, len(data) - 1)
        if start > end or start >= len(data):
            raise HTTPException(416, "invalid range")
        chunk = data[start : end + 1]
        headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
        headers["Content-Length"] = str(len(chunk))
        return Response(content=chunk, status_code=206, media_type=content_type, headers=headers)
    headers["Content-Length"] = str(len(data))
    return Response(content=data, media_type=content_type, headers=headers)
