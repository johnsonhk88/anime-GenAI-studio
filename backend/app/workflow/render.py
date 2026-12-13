from __future__ import annotations

STEPS = ("story", "world", "shot_image", "shot_video", "voice", "music", "final")

RENDER_DEFAULTS = {
    "image_size": "1024x1024",
    "image_quality": "",
    "video_resolution": "720p",
    "video_aspect": "16:9",
}

IMAGE_SIZES = {"1024x1024", "1536x1024", "1024x1536", "1280x720", "720x1280"}
IMAGE_QUALITIES = {"", "low", "medium", "high"}
VIDEO_RESOLUTIONS = {"480p", "720p", "1080p"}
VIDEO_ASPECTS = {"16:9", "9:16", "1:1"}


def project_render(project) -> dict:
    raw = getattr(project, "render", None) or {}
    if not isinstance(raw, dict):
        raw = {}
    resolved = dict(RENDER_DEFAULTS)
    for key, value in raw.items():
        if key in RENDER_DEFAULTS and value not in (None,):
            resolved[key] = str(value)
    return resolved


def merge_render(current: dict | None, patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise ValueError("render must be an object")
    merged = project_render(type("Row", (), {"render": current or {}})())
    checks = {
        "image_size": IMAGE_SIZES,
        "image_quality": IMAGE_QUALITIES,
        "video_resolution": VIDEO_RESOLUTIONS,
        "video_aspect": VIDEO_ASPECTS,
    }
    unknown = set(patch) - set(checks)
    if unknown:
        raise ValueError(f"unknown render setting: {', '.join(sorted(unknown))}")
    for key, allowed in checks.items():
        if key not in patch:
            continue
        value = "" if patch[key] is None else str(patch[key]).strip()
        if value not in allowed:
            raise ValueError(f"{key} must be one of {', '.join(sorted(allowed)) or 'empty'}")
        merged[key] = value
    return merged
