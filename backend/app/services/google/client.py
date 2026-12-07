"""Google AI Studio calls via the google-genai SDK.

Image and video follow backend/notebooks/google-ai-studio-gemini-test.ipynb:
generate_content for stills, Interactions API for Gemini Omni video.
"""

from __future__ import annotations

import base64
import time
from typing import Any, Optional

VIDEO_API_VERSION = "v1beta"
_TERMINAL_OK = {"completed", "succeeded", "success"}
_TERMINAL_FAIL = {"failed", "error", "cancelled", "canceled"}
_ASPECT_RATIOS = {
    "1:1": 1.0,
    "16:9": 16 / 9,
    "9:16": 9 / 16,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
    "3:2": 3 / 2,
    "2:3": 2 / 3,
    "21:9": 21 / 9,
}


def aspect_ratio_from_size(size: str) -> str:
    """Map a WxH size or an already-named ratio onto a Gemini image aspect ratio."""
    raw = (size or "").strip().lower().replace(" ", "")
    if not raw:
        return "1:1"
    if ":" in raw and "x" not in raw:
        return raw
    if "x" not in raw:
        return "1:1"
    try:
        width_s, height_s = raw.split("x", 1)
        width, height = int(width_s), int(height_s)
    except ValueError:
        return "1:1"
    if width <= 0 or height <= 0:
        return "1:1"
    ratio = width / height
    return min(_ASPECT_RATIOS, key=lambda name: abs(_ASPECT_RATIOS[name] - ratio))


def video_duration_label(duration: float) -> str:
    """Interactions API wants a string like '8s', not a float."""
    try:
        seconds = int(float(duration) + 0.5)
    except (TypeError, ValueError):
        seconds = 8
    return f"{max(1, seconds)}s"


def video_resolution_label(resolution: str) -> str:
    """Pass named resolutions through. Pixel sizes become height-p. Do not downgrade."""
    raw = (resolution or "").strip().lower().replace(" ", "")
    if not raw:
        return "720p"
    if raw.endswith("p") and raw[:-1].isdigit():
        return raw
    if "x" in raw:
        height_s = raw.split("x", 1)[1]
        if height_s.isdigit():
            return f"{int(height_s)}p"
    return raw


def image_bytes_from_response(response: Any) -> bytes:
    for part in _iter_parts(response):
        inline = getattr(part, "inline_data", None)
        if inline is None and isinstance(part, dict):
            inline = part.get("inlineData") or part.get("inline_data")
        data = _inline_data(inline)
        if data:
            return _decode_media(data)
        as_image = getattr(part, "as_image", None)
        if callable(as_image):
            image = as_image()
            raw = getattr(image, "image_bytes", None) if image is not None else None
            if raw:
                return bytes(raw)
    raise RuntimeError("Google image response contained no image bytes")


def media_block(interaction: Any, kind: str) -> Any:
    """Last output video/audio block, including step-based responses."""
    direct = getattr(interaction, f"output_{kind}", None)
    if direct is not None and getattr(direct, "data", None):
        return direct
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) == "model_output":
            for block in getattr(step, "content", None) or []:
                if getattr(block, "type", None) == kind and getattr(block, "data", None):
                    return block
    return None


def video_bytes_from_interaction(interaction: Any) -> bytes:
    block = media_block(interaction, "video")
    if block is None:
        raise RuntimeError("Gemini video interaction returned no video block")
    return _decode_media(block.data)


def interaction_status(interaction: Any) -> str:
    status = getattr(interaction, "status", None)
    if not status:
        status = getattr(interaction, "state", None)
    return str(status or "").lower()


def poll_interaction(
    client: Any,
    interaction: Any,
    *,
    timeout: float = 600.0,
    interval: float = 5.0,
) -> Any:
    """Return a finished interaction. Sync creates (no status) are not polled.

    Non-terminal jobs use client.interactions.get — the SDK poll, not a hand-rolled REST URL.
    """
    status = interaction_status(interaction)
    if not status or status in _TERMINAL_OK:
        return interaction
    if status in _TERMINAL_FAIL:
        raise _interaction_failure(interaction, status)

    interaction_id = getattr(interaction, "id", None)
    if not interaction_id:
        raise RuntimeError(f"Gemini video interaction is {status} but has no id to poll")

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(interval)
        interaction = client.interactions.get(id=interaction_id, api_version=VIDEO_API_VERSION)
        status = interaction_status(interaction)
        if not status or status in _TERMINAL_OK:
            return interaction
        if status in _TERMINAL_FAIL:
            raise _interaction_failure(interaction, status)
    raise TimeoutError(f"Timed out polling Gemini video interaction {interaction_id}")


def generate_studio_image(api_key: str, model: str, prompt: str, size: str) -> bytes:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio=aspect_ratio_from_size(size)),
        ),
    )
    return image_bytes_from_response(response)


def generate_studio_video(
    api_key: str,
    model: str,
    prompt: str,
    *,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    timeout: float = 600.0,
) -> bytes:
    from google import genai

    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model=model,
        input=prompt,
        response_format={
            "type": "video",
            "duration": video_duration_label(duration),
            "aspect_ratio": aspect_ratio or "16:9",
            "resolution": video_resolution_label(resolution),
        },
        api_version=VIDEO_API_VERSION,
    )
    finished = poll_interaction(client, interaction, timeout=timeout)
    return video_bytes_from_interaction(finished)


def _iter_parts(response: Any):
    parts = getattr(response, "parts", None)
    if parts:
        yield from parts
        return
    if isinstance(response, dict):
        for candidate in response.get("candidates") or []:
            content = candidate.get("content") or {}
            yield from content.get("parts") or []
        return
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        yield from getattr(content, "parts", None) or []


def _inline_data(inline: Any) -> Optional[bytes | str]:
    if inline is None:
        return None
    if isinstance(inline, dict):
        return inline.get("data")
    return getattr(inline, "data", None)


def _decode_media(data: Any) -> bytes:
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return base64.b64decode(data)
    raise RuntimeError("Gemini media block had no decodable data")


def _interaction_failure(interaction: Any, status: str) -> RuntimeError:
    errors = getattr(interaction, "errors", None)
    if errors is None:
        errors = getattr(interaction, "error", None)
    return RuntimeError(f"Gemini video interaction failed: status={status} errors={errors}")
