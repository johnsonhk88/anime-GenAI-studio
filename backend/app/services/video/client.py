from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx

from app.core.config import Settings, get_settings, profile_api_key, profile_base_url, profile_model
from app.core.profiles import VIDEO_PROFILES, require_profile
from app.services.artifacts import output_path, put_bytes, safe_name, write_bytes
from app.services.http import join_url, request
from app.services.mode_factory import resolve_slots
from app.services.reapi.client import ReapiClient
from app.services.reapi.params import clamp_duration, http_urls, named_resolution, video_family


@dataclass
class VideoResult:
    clip_path: str
    provider: str
    model: str
    duration: float
    resolution: str = "1280x720"
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "clip_path": self.clip_path,
            "duration": self.duration,
            "resolution": self.resolution,
            "provider": self.provider,
            "model": self.model,
            **self.extra,
        }


def _download(url: str, dest: Path) -> str:
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https"):
        response = httpx.get(url, timeout=300.0, follow_redirects=True)
        response.raise_for_status()
        return write_bytes(dest, response.content)
    return url


def _poll_until(url: str, api_key: Optional[str], timeout: float = 600.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = request("GET", url, api_key=api_key, timeout=30.0)
        data = response.json()
        status = (data.get("status") or data.get("state") or "").lower()
        if status in ("completed", "succeeded", "success"):
            return data
        if status in ("failed", "error", "cancelled"):
            raise RuntimeError(f"Video job failed: {data}")
        time.sleep(3)
    raise TimeoutError(f"Timed out polling {url}")


def _seedance_openrouter(
    *,
    base_url: str,
    api_key: Optional[str],
    model: str,
    prompt: str,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    generate_audio: bool,
    image_urls: list[str],
) -> VideoResult:
    content: list[dict] = [{"type": "text", "text": prompt}]
    for url in image_urls:
        content.append({"type": "image_url", "image_url": {"url": url}})
    response = request(
        "POST",
        join_url(base_url, "chat/completions"),
        api_key=api_key,
        json={
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "modalities": ["video", "audio"] if generate_audio else ["video"],
        },
        headers={
            "HTTP-Referer": "https://github.com/johnsonhk88/anime-GenAI-studio",
            "X-Title": "anime-GenAI-studio",
        },
        timeout=600.0,
    )
    payload = response.json()
    dest = output_path("clips", f"{safe_name(prompt)}_seedance.mp4")
    video_url = None
    choices = payload.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        videos = message.get("videos") or payload.get("videos") or []
        if videos:
            video_url = videos[0].get("url") or videos[0].get("video_url")
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") in ("video_url", "video"):
                    video_url = (part.get("video_url") or {}).get("url") or part.get("url")
    if not video_url:
        video_url = payload.get("url") or (payload.get("output") or {}).get("url")
    if video_url:
        _download(video_url, dest)
    return VideoResult(
        clip_path=str(dest) if dest.exists() else (video_url or str(dest)),
        provider="seedance_2.5",
        model=model,
        duration=duration,
        resolution=resolution,
        extra={"backend": "openrouter", "aspect_ratio": aspect_ratio, "raw_keys": list(payload.keys())},
    )


def _seedance_direct(
    *,
    base_url: str,
    api_key: Optional[str],
    model: str,
    prompt: str,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    generate_audio: bool,
    image_urls: list[str],
) -> VideoResult:
    if not base_url:
        raise RuntimeError("SEEDANCE_BASE_URL is required when SEEDANCE_BACKEND=direct")
    body = {
        "model": model,
        "prompt": prompt,
        "duration": int(duration),
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "generate_audio": generate_audio,
    }
    if image_urls:
        body["image"] = image_urls[0]
        body["reference_images"] = image_urls
    response = request(
        "POST",
        join_url(base_url, "v1/videos"),
        api_key=api_key,
        json=body,
        timeout=60.0,
    )
    payload = response.json()
    job_id = payload.get("id") or payload.get("request_id") or (payload.get("data") or {}).get("id")
    poll_url = payload.get("polling_url") or (join_url(base_url, f"v1/videos/{job_id}") if job_id else None)
    if poll_url:
        payload = _poll_until(poll_url, api_key)
    dest = output_path("clips", f"{safe_name(prompt)}_seedance.mp4")
    video_url = (
        payload.get("url")
        or payload.get("output_url")
        or (payload.get("output") or {}).get("url")
        or (payload.get("data") or {}).get("output_url")
    )
    if video_url:
        _download(video_url, dest)
    return VideoResult(
        clip_path=str(dest) if dest.exists() else (video_url or str(dest)),
        provider="seedance_2.5",
        model=model,
        duration=duration,
        resolution=resolution,
        extra={"backend": "direct", "job_id": job_id},
    )


def reapi_video_body(
    *,
    model: str,
    prompt: str,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    generate_audio: bool,
    image_urls: Optional[list[str]] = None,
    resolution_override: Optional[str] = None,
) -> tuple[dict, list[str], dict]:
    """Build a POST /videos/generations body. Returns (body, ignored refs, notes)."""
    family = video_family(model)
    chosen = resolution_override or resolution or "720p"
    refs, ignored = http_urls(image_urls)
    ratio = aspect_ratio or "16:9"
    notes: dict = {}
    body: dict = {"model": model, "prompt": prompt}
    if family == "seedance":
        sent = clamp_duration(duration, 4, 30)
        body.update(
            {
                "resolution": named_resolution(chosen, case="lower"),
                "duration": sent,
                "size": ratio,
                "generate_audio": bool(generate_audio),
            }
        )
    elif family == "wan":
        sent = clamp_duration(duration, 2, 30)
        body.update(
            {
                "resolution": named_resolution(chosen, case="upper"),
                "duration": sent,
                "size": ratio,
                "audio": bool(generate_audio),
                "content_filter": True,
            }
        )
    elif family == "omni":
        sent = clamp_duration(duration, 1, 30)
        body.update(
            {
                "resolution": named_resolution(chosen, case="lower"),
                "duration": sent,
                "aspect_ratio": ratio,
            }
        )
    else:
        sent = clamp_duration(duration, 1, 30)
        body.update(
            {
                "resolution": named_resolution(chosen, case="lower"),
                "duration": sent,
                "size": ratio,
            }
        )
    if refs:
        body["image_urls"] = refs
    try:
        requested = int(float(duration) + 0.5)
    except (TypeError, ValueError):
        requested = sent
    if sent != requested:
        notes["duration_sent"] = sent
    return body, ignored, notes


def _materialize_refs(values: Optional[list[str]]) -> list[str]:
    from app.services.storage.store import public_url

    materialized = []
    for item in values or []:
        public = public_url(item) if item else ""
        materialized.append(public or str(item or ""))
    return materialized


def _reapi_video(
    *,
    api_key: Optional[str],
    model: str,
    prompt: str,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    generate_audio: bool,
    image_urls: list[str],
    project_id: str,
    settings: Settings,
) -> VideoResult:
    if not api_key:
        raise RuntimeError("REAPI_API_KEY or REAPI_KEY is required for reapi")
    body, ignored, notes = reapi_video_body(
        model=model,
        prompt=prompt,
        duration=duration,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
        generate_audio=generate_audio,
        image_urls=_materialize_refs(image_urls),
        resolution_override=settings.reapi_video_resolution,
    )
    result = ReapiClient(
        profile_base_url("video", "reapi", settings),
        api_key,
        poll_interval=settings.reapi_poll_interval,
    ).run(
        "videos/generations",
        body,
        kind="video",
        timeout=settings.reapi_video_timeout,
    )
    stored = put_bytes(
        result.data,
        project_id=project_id,
        kind="panel_clip",
        filename=f"{safe_name(prompt)}_reapi.{result.extension}",
        content_type=result.content_type or "video/mp4",
    )
    extra = {
        "task_id": result.task_id,
        "credits": result.credits,
        "source_url": result.urls[0],
        "aspect_ratio": aspect_ratio,
        "duration_sent": body.get("duration"),
        **notes,
    }
    if ignored:
        extra["ignored_image_urls"] = ignored
        extra["note"] = (
            "reAPI only accepts public HTTP(S) reference URLs; "
            "set S3_PUBLIC_BASE_URL or start the cloudflared tunnel"
        )
    return VideoResult(
        clip_path=stored.key,
        provider="reapi",
        model=model,
        duration=float(body.get("duration") or duration),
        resolution=str(body.get("resolution") or resolution),
        extra=extra,
    )


def _gemini_omni(
    *,
    api_key: Optional[str],
    model: str,
    prompt: str,
    duration: float,
    resolution: str,
    aspect_ratio: str,
    image_urls: list[str],
) -> VideoResult:
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY or GOOGLE_API_KEY is required for gemini_omni")
    from app.services.google.client import generate_studio_video

    raw = generate_studio_video(
        api_key,
        model,
        prompt,
        duration=duration,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
    )
    dest = output_path("clips", f"{safe_name(prompt)}_gemini_omni.mp4")
    write_bytes(dest, raw)
    extra: dict = {"backend": "google_ai_studio", "aspect_ratio": aspect_ratio}
    if image_urls:
        extra["ignored_image_urls"] = list(image_urls)
        extra["note"] = "gemini_omni is text-to-video; reference images stay on seedance_2.5"
    return VideoResult(
        clip_path=str(dest),
        provider="gemini_omni",
        model=model,
        duration=duration,
        resolution=resolution,
        extra=extra,
    )


def _comfy_video(provider: str, base_url: str, prompt: str, duration: float) -> VideoResult:
    workflow_name = "minimax_h3.json" if provider == "minimax_h3" else "ltx_2.5.json"
    workflow_path = Path("workflows") / workflow_name
    if not workflow_path.exists():
        raise RuntimeError(
            f"Local video provider '{provider}' needs backend/workflows/{workflow_name}."
        )
    import json

    workflow = json.loads(workflow_path.read_text())
    response = request("POST", join_url(base_url, "prompt"), json={"prompt": workflow}, timeout=30.0)
    dest = output_path("clips", f"{safe_name(prompt)}_{provider}.mp4")
    return VideoResult(
        clip_path=str(dest),
        provider=provider,
        model=provider,
        duration=duration,
        extra={"prompt_id": response.json().get("prompt_id"), "pending": True},
    )


class VideoClient:
    def __init__(self, provider: str, mode: str = "hybrid", model: Optional[str] = None):
        self.provider = provider
        self.mode = mode
        self.model = model
        self.settings = get_settings()

    def generate(
        self,
        prompt: str,
        *,
        duration: float = 8.0,
        resolution: str = "720p",
        aspect_ratio: str = "16:9",
        generate_audio: bool = True,
        image_urls: Optional[list[str]] = None,
        project_id: str = "shared",
    ) -> VideoResult:
        require_profile(VIDEO_PROFILES, self.provider, "video")
        image_urls = image_urls or []
        model = self.model or profile_model("video", self.provider, self.settings)
        if self.provider == "reapi":
            return _reapi_video(
                api_key=profile_api_key("video", self.provider, self.settings),
                model=model,
                prompt=prompt,
                duration=duration,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                generate_audio=generate_audio,
                image_urls=image_urls,
                project_id=project_id,
                settings=self.settings,
            )
        if self.provider == "seedance_2.5":
            api_key = profile_api_key("video", self.provider, self.settings)
            if self.settings.seedance_backend == "direct":
                return _seedance_direct(
                    base_url=self.settings.seedance_base_url or "",
                    api_key=api_key,
                    model=model,
                    prompt=prompt,
                    duration=duration,
                    resolution=resolution,
                    aspect_ratio=aspect_ratio,
                    generate_audio=generate_audio,
                    image_urls=image_urls,
                )
            return _seedance_openrouter(
                base_url=profile_base_url("video", self.provider, self.settings),
                api_key=api_key,
                model=model,
                prompt=prompt,
                duration=duration,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                generate_audio=generate_audio,
                image_urls=image_urls,
            )
        if self.provider == "gemini_omni":
            return _gemini_omni(
                api_key=profile_api_key("video", self.provider, self.settings),
                model=model,
                prompt=prompt,
                duration=duration,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                image_urls=image_urls,
            )
        if self.provider in ("minimax_h3", "ltx_2.5"):
            return _comfy_video(
                self.provider,
                profile_base_url("video", self.provider, self.settings),
                prompt,
                duration,
            )
        if self.provider == "veo":
            raise RuntimeError(
                "Video provider 'veo' is not implemented. "
                "Use VIDEO_PROVIDER=reapi for reAPI, or gemini_omni for Google AI Studio video."
            )
        raise RuntimeError(f"Unsupported video provider: {self.provider}")


def get_video_client(
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> VideoClient:
    return VideoClient(provider or resolve_slots(mode).video, mode=mode, model=model)


def generate_video(
    prompt: str,
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs,
) -> VideoResult:
    return get_video_client(mode, provider=provider, model=model).generate(prompt, **kwargs)
