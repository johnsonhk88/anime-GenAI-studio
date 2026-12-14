"""Pure helpers for reAPI request bodies. No HTTP."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

_RATIOS = {
    "1:1": 1.0,
    "16:9": 16 / 9,
    "9:16": 9 / 16,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
    "3:2": 3 / 2,
    "2:3": 2 / 3,
    "21:9": 21 / 9,
    "4:5": 4 / 5,
    "5:4": 5 / 4,
    "1:4": 0.25,
    "4:1": 4.0,
    "1:8": 0.125,
    "8:1": 8.0,
}

FLUX_RATIOS = ("1:1", "4:3", "3:4", "16:9", "9:16", "3:2", "2:3")
NANO_RATIOS = (
    "1:1",
    "1:4",
    "1:8",
    "2:3",
    "3:2",
    "3:4",
    "4:1",
    "4:3",
    "4:5",
    "5:4",
    "8:1",
    "9:16",
    "16:9",
    "21:9",
)

TTS_EMOTIONS = {"happy", "sad", "angry", "fearful", "disgusted", "surprised", "calm"}

_CONTENT_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "video/mp4": "mp4",
    "video/webm": "webm",
    "video/quicktime": "mov",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/flac": "flac",
    "audio/ogg": "ogg",
}
_KNOWN_EXTENSIONS = set(_CONTENT_EXTENSIONS.values()) | {"jpeg"}


def _ratio_value(name: str) -> float:
    if name in _RATIOS:
        return _RATIOS[name]
    left, right = name.split(":", 1)
    return int(left) / int(right)


def nearest_aspect_ratio(size: str, allowed: tuple[str, ...] | None = None) -> str:
    """Map a WxH size or a named ratio onto the closest allowed ratio."""
    choices = allowed or tuple(_RATIOS)
    fallback = "1:1" if "1:1" in choices else choices[0]
    raw = (size or "").strip().lower().replace(" ", "")
    if not raw:
        return fallback
    if ":" in raw and "x" not in raw:
        if raw in choices:
            return raw
        try:
            ratio = _ratio_value(raw)
        except (ValueError, ZeroDivisionError):
            return fallback
        return min(choices, key=lambda name: abs(_ratio_value(name) - ratio))
    if "x" not in raw:
        return fallback
    try:
        width_s, height_s = raw.split("x", 1)
        width, height = int(width_s), int(height_s)
    except ValueError:
        return fallback
    if width <= 0 or height <= 0:
        return fallback
    ratio = width / height
    return min(choices, key=lambda name: abs(_ratio_value(name) - ratio))


def reapi_slot(model: str) -> str:
    """Which studio slot a reAPI wire id belongs to. Empty if it is not media."""
    mid = (model or "").strip().lower()
    if not mid:
        return ""
    if mid.startswith("seed-audio"):
        return "music"
    if mid.startswith(("suno-", "mureka-")):
        if mid.endswith("-video") or "music-video" in mid:
            return "video"
        if mid in {"suno-lyrics"}:
            return ""
        return "music"
    if mid.startswith(("speech-", "asr-", "audio-", "seed-audio-")):
        return "tts"
    video_markers = (
        "-video",
        "video-",
        "seedance",
        "veo",
        "pixverse",
        "happyhorse",
        "happywan",
        "vidu",
        "magi-",
        "wan2.",
        "wan3.",
        "kling-",
        "omni",
    )
    image_markers = (
        "image",
        "gpt-image",
        "seedream",
        "imagen",
        "nano-banana",
        "qwen-image",
        "mai-image",
        "z-image",
        "mj-",
        "midjourney",
        "flux",
    )
    is_video = any(marker in mid for marker in video_markers) or mid.startswith("minimax-h3")
    is_image = any(marker in mid for marker in image_markers)
    if is_image and is_video:
        return "image" if "image" in mid and "video" not in mid else "video"
    if is_image:
        return "image"
    if is_video:
        return "video"
    return ""


def image_family(model: str) -> str:
    mid = (model or "").lower()
    if mid.startswith("gpt-image"):
        return "gpt_image"
    if mid.startswith("nano-banana") or "flash-image" in mid or mid.endswith("-image-preview") or "pro-image" in mid:
        return "nano"
    if mid.startswith("flux"):
        return "flux"
    if "seedream" in mid:
        return "seedream"
    return "generic"


def video_family(model: str) -> str:
    mid = (model or "").lower()
    if "seedance" in mid:
        return "seedance"
    if mid.startswith("wan"):
        return "wan"
    if mid.startswith("gemini-omni") or mid.startswith("veo"):
        return "omni"
    return "generic"


def image_resolution_tier(value: str, *, case: str = "lower") -> str:
    raw = (value or "1k").strip().lower().replace(" ", "")
    if raw.endswith("k") and raw[:-1].replace(".", "", 1).isdigit():
        label = raw
    else:
        label = "1k"
    return label.upper() if case == "upper" else label


def flux_resolution(value: str) -> str:
    tier = image_resolution_tier(value, case="upper")
    return tier if tier in {"1K", "2K"} else "1K"


def named_resolution(resolution: str, *, case: str = "lower") -> str:
    """Turn 720p / 1280x720 / 1080P into a named resolution."""
    raw = (resolution or "").strip().lower().replace(" ", "")
    if not raw:
        label = "720p"
    elif raw.endswith("p") and raw[:-1].isdigit():
        label = raw
    elif raw.endswith("k") and raw[:-1].replace(".", "", 1).isdigit():
        label = raw
    elif "x" in raw:
        height = raw.split("x", 1)[1]
        label = f"{int(height)}p" if height.isdigit() else "720p"
    elif raw.isdigit():
        label = f"{raw}p"
    else:
        label = raw
    return label.upper() if case == "upper" else label.lower()


def clamp_duration(duration: float, minimum: int, maximum: int = 30) -> int:
    try:
        seconds = int(float(duration) + 0.5)
    except (TypeError, ValueError):
        seconds = minimum
    if seconds < 1:
        seconds = minimum
    return max(minimum, min(maximum, seconds))


def http_urls(values: list[str] | None) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    ignored: list[str] = []
    for item in values or []:
        text = str(item or "").strip()
        if not text:
            continue
        if text.startswith(("http://", "https://", "data:")):
            kept.append(text)
        else:
            ignored.append(text)
    return kept, ignored


def reference_data_url(data: bytes, content_type: str) -> str:
    """Inline bytes as a data URL. reAPI rejects these; kept for local callers."""
    import base64

    mime = (content_type or "image/png").split(";", 1)[0].strip() or "image/png"
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def host_reference(data: bytes, filename: str, content_type: str = "image/jpeg") -> str:
    """Put a picture on a public host reAPI can download.

    reAPI rejects data URLs, and its fetcher often cannot resolve a
    trycloudflare.com quick-tunnel name. Catbox returns a plain https URL.
    """
    import httpx

    name = (filename or "reference.jpg").rsplit("/", 1)[-1] or "reference.jpg"
    mime = (content_type or "image/jpeg").split(";", 1)[0].strip() or "image/jpeg"
    response = httpx.post(
        "https://catbox.moe/user/api.php",
        data={"reqtype": "fileupload"},
        files={"fileToUpload": (name, data, mime)},
        timeout=60.0,
    )
    response.raise_for_status()
    url = response.text.strip()
    if not url.startswith("https://"):
        raise RuntimeError(url or "reference host did not return a URL")
    return url


def looks_like_voice_id(voice: str) -> bool:
    text = (voice or "").strip()
    if not text or any(char in text for char in " /\\"):
        return False
    return "_" in text and len(text) <= 256


def parse_voice_map(raw: str | None) -> dict[str, str]:
    if not raw or not str(raw).strip():
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("REAPI_TTS_VOICE_MAP must be a JSON object")
    return {str(key): str(value) for key, value in data.items() if str(value).strip()}


def resolve_tts_voice(voice: str, *, default: str, mapping: dict[str, str] | None) -> str:
    raw = (voice or "").strip()
    table = {
        str(key).strip().lower(): str(value).strip()
        for key, value in (mapping or {}).items()
        if str(value).strip()
    }
    mapped = table.get(raw.lower())
    if mapped:
        return mapped
    if looks_like_voice_id(raw):
        return raw
    return (default or "").strip() or "English_Trustworthy_Man"


def media_extension(url: str, content_type: str, default: str) -> str:
    ctype = (content_type or "").split(";", 1)[0].strip().lower()
    if ctype in _CONTENT_EXTENSIONS:
        return _CONTENT_EXTENSIONS[ctype]
    suffix = Path(urlparse(url).path).suffix.lstrip(".").lower()
    if suffix == "jpeg":
        return "jpg"
    if suffix in _KNOWN_EXTENSIONS:
        return suffix
    return default
