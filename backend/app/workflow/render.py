from __future__ import annotations

STEPS = ("story", "world", "shot_image", "shot_video", "voice", "music", "final")

RENDER_DEFAULTS = {
    "image_size": "1024x1024",
    "image_quality": "",
    "video_resolution": "720p",
    "video_aspect": "16:9",
    "voice_id": "English_Trustworthy_Man",
    "voice_speed": "1",
    "voice_emotion": "",
    "voice_format": "wav",
    "music_duration": "30",
    "music_prompt": "",
    "music_instrumental": "true",
    "music_version": "V6",
}

IMAGE_SIZES = {"1024x1024", "1536x1024", "1024x1536", "1280x720", "720x1280"}
IMAGE_QUALITIES = {"", "low", "medium", "high"}
VIDEO_RESOLUTIONS = {"480p", "720p", "1080p"}
VIDEO_ASPECTS = {"16:9", "9:16", "1:1"}
VOICE_SPEEDS = {"0.8", "1", "1.2", "1.5"}
VOICE_EMOTIONS = {"", "happy", "sad", "angry", "fearful", "disgusted", "surprised", "calm"}
VOICE_FORMATS = {"wav", "mp3"}
MUSIC_DURATIONS = {"10", "20", "30", "45", "60"}
MUSIC_VERSIONS = {"V6", "V6_MINI", "V6_WILD"}
MUSIC_INSTRUMENTAL = {"true", "false"}
REF_KINDS = {"asset", "character", "scene", "object", "panel"}


def project_render(project) -> dict:
    raw = getattr(project, "render", None) or {}
    if not isinstance(raw, dict):
        raw = {}
    resolved = dict(RENDER_DEFAULTS)
    for key, value in raw.items():
        if key in RENDER_DEFAULTS and value not in (None,):
            resolved[key] = str(value)
    refs = raw.get("references")
    resolved["references"] = refs if isinstance(refs, dict) else {}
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
        "voice_id": None,
        "voice_speed": VOICE_SPEEDS,
        "voice_emotion": VOICE_EMOTIONS,
        "voice_format": VOICE_FORMATS,
        "music_duration": MUSIC_DURATIONS,
        "music_prompt": None,
        "music_instrumental": MUSIC_INSTRUMENTAL,
        "music_version": MUSIC_VERSIONS,
    }
    unknown = set(patch) - set(checks) - {"references"}
    if unknown:
        raise ValueError(f"unknown render setting: {', '.join(sorted(unknown))}")
    for key, allowed in checks.items():
        if key not in patch:
            continue
        value = "" if patch[key] is None else str(patch[key]).strip()
        if allowed is not None and value not in allowed:
            raise ValueError(f"{key} must be one of {', '.join(sorted(item for item in allowed if item)) or 'empty'}")
        if key == "voice_id" and not value:
            raise ValueError("voice_id is required")
        merged[key] = value
    if "references" in patch:
        merged["references"] = _references(patch.get("references"))
    elif isinstance((current or {}).get("references"), dict):
        merged["references"] = (current or {})["references"]
    return merged


def _references(value) -> dict:
    if not isinstance(value, dict):
        raise ValueError("references must be an object")
    cleaned = {}
    for step, tokens in value.items():
        if step not in STEPS:
            raise ValueError(f"unknown reference step '{step}'")
        if not isinstance(tokens, list):
            raise ValueError(f"references for {step} must be a list")
        kept = []
        for token in tokens:
            text = str(token or "").strip()
            kind, _, ident = text.partition(":")
            if kind not in REF_KINDS or not ident:
                raise ValueError(f"bad reference '{text}'")
            if text not in kept:
                kept.append(text)
        cleaned[step] = kept
    return cleaned
