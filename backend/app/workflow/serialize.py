from __future__ import annotations

from app.db.models import Job, Project
from app.core.config import get_settings
from app.services.storage.store import media_url
from app.workflow.engine import project_engine
from app.workflow.render import project_render
from app.workflow.versions import version_payload


def object_uri(key: str | None) -> str:
    if not key:
        return ""
    settings = get_settings()
    if settings.storage_backend == "s3":
        return f"s3://{settings.s3_bucket}/{key.lstrip('/')}"
    return key


def job_payload(job: Job) -> dict:
    return {
        "id": job.id,
        "type": job.type,
        "status": job.status,
        "error": job.error,
        "result": job.result,
        "target_id": job.target_id,
    }


def _row(model, extra: dict | None = None) -> dict:
    image_key = getattr(model, "image_path", None)
    data = {
        "id": model.id,
        "name": getattr(model, "name", None),
        "description": getattr(model, "description", None),
        "prompt": getattr(model, "prompt", None),
        "image_path": image_key,
        "image_url": media_url(image_key) if image_key else None,
        "locked": getattr(model, "locked", None),
    }
    if extra:
        data.update(extra)
    return {k: v for k, v in data.items() if v is not None}


def project_payload(project: Project) -> dict:
    board = project.storyboards[0] if project.storyboards else None
    panels = []
    if board:
        panels = [
            {
                "id": p.id,
                "order": p.order,
                "caption": p.caption,
                "camera": p.camera,
                "duration": p.duration,
                "prompt": p.prompt,
                "scene": p.scene_name,
                "characters": p.character_names or [],
                "objects": p.object_names or [],
                "still_path": p.still_path,
                "still_url": media_url(p.still_path),
                "clip_path": p.clip_path,
                "clip_url": media_url(p.clip_path),
                "versions": version_payload(
                    project,
                    "panel",
                    p.id,
                    currents={"still": p.still_path, "clip": p.clip_path},
                ),
            }
            for p in sorted(board.panels, key=lambda x: x.order)
        ]
    conversation = project.conversations[0] if project.conversations else None
    messages = []
    if conversation:
        messages = [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "step": m.step or "story",
                "actions": m.actions or [],
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in sorted(conversation.messages, key=lambda x: (str(x.created_at or ""), x.id))
        ]
    return {
        "id": project.id,
        "title": project.title,
        "mode": project.mode,
        "status": project.status,
        "brief": project.brief,
        "engine": project_engine(project).to_dict(),
        "render": project_render(project),
        "characters": [
            _row(c, {"versions": version_payload(project, "character", c.id, "image", c.image_path)})
            for c in project.characters
        ],
        "scenes": [
            _row(s, {"versions": version_payload(project, "scene", s.id, "image", s.image_path)})
            for s in project.scenes
        ],
        "objects": [
            _row(o, {"versions": version_payload(project, "object", o.id, "image", o.image_path)})
            for o in project.objects
        ],
        "panels": panels,
        "vo_lines": [
            {
                "id": v.id,
                "panel_order": v.panel_order,
                "speaker": v.speaker,
                "text": v.text,
                "emotion": v.emotion,
                "takes": [
                    {
                        "id": t.id,
                        "audio_path": t.audio_path,
                        "audio_url": media_url(t.audio_path),
                        "provider": t.provider,
                        "voice": t.voice,
                    }
                    for t in v.takes
                ],
            }
            for v in sorted(project.vo_lines, key=lambda x: (x.panel_order, x.speaker))
        ],
        "music_cues": [
            {
                "id": c.id,
                "name": c.name,
                "mood_prompt": c.mood_prompt,
                "duration": c.duration,
                "audio_path": c.audio_path,
                "audio_url": media_url(c.audio_path),
            }
            for c in project.music_cues
        ],
        "jobs": [
            job_payload(j)
            for j in sorted(project.jobs, key=lambda x: (str(x.created_at or ""), x.id))
        ],
        "messages": messages,
        "assets": [
            {
                "id": a.id,
                "kind": a.kind,
                "path": a.path,
                "storage_key": a.storage_key or a.path,
                "content_type": a.content_type,
                "size_bytes": a.size_bytes,
                "original_name": a.original_name,
                "step": a.step or "",
                "object_uri": object_uri(a.storage_key or a.path),
                "url": media_url(a.storage_key or a.path),
            }
            for a in project.assets
        ],
    }
