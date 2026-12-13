"""Generated pictures and clips are kept. The current path is only a pointer."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import MediaVersion, Project
from app.services.storage.store import media_url


def remember(
    db: Session,
    project: Project,
    owner_type: str,
    owner_id: str,
    kind: str,
    path: str,
) -> MediaVersion | None:
    path = (path or "").strip()
    if not path or path.startswith(("http://", "https://")):
        return None
    for row in project.media_versions:
        if row.owner_type == owner_type and row.owner_id == owner_id and row.kind == kind and row.path == path:
            return row
    row = MediaVersion(
        project_id=project.id,
        owner_type=owner_type,
        owner_id=owner_id,
        kind=kind,
        path=path,
    )
    project.media_versions.append(row)
    db.flush()
    return row


def _item(row: MediaVersion | None, *, kind: str, path: str, current: bool, created_at=None, version_id: str = "") -> dict:
    return {
        "id": version_id or (row.id if row is not None else ""),
        "kind": kind,
        "path": path,
        "url": media_url(path),
        "current": current,
        "created_at": created_at.isoformat() if created_at else None,
    }


def version_payload(
    project: Project,
    owner_type: str,
    owner_id: str,
    kind: str | None = None,
    current_path: str = "",
    currents: dict | None = None,
) -> list[dict]:
    rows = [
        row
        for row in project.media_versions
        if row.owner_type == owner_type and row.owner_id == owner_id and (not kind or row.kind == kind)
    ]
    rows.sort(key=lambda row: (row.created_at is None, str(row.created_at or ""), row.id))
    seen: set[tuple[str, str]] = set()
    items = []
    for row in rows:
        seen.add((row.kind, row.path))
        if currents:
            current = row.path == (currents.get(row.kind) or "")
        else:
            current = row.path == current_path
        items.append(_item(row, kind=row.kind, path=row.path, current=current, created_at=row.created_at))
    extras = {}
    if kind and current_path:
        extras[kind] = current_path
    if currents:
        extras.update(currents)
    for item_kind, path in extras.items():
        if path and (item_kind, path) not in seen:
            items.insert(0, _item(None, kind=item_kind, path=path, current=True))
    return items
