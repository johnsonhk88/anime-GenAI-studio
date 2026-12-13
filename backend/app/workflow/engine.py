from __future__ import annotations

from app.core.engine import Engine, resolve_engine

FIELDS = (
    "llm_profile",
    "llm_model",
    "image_provider",
    "image_model",
    "video_provider",
    "video_model",
    "tts_profile",
    "tts_model",
    "music_profile",
    "music_model",
)


def project_overrides(project) -> dict[str, str]:
    return {field: (getattr(project, field, "") or "") for field in FIELDS}


def project_engine(project) -> Engine:
    return resolve_engine(project.mode or "hybrid", project_overrides(project))
