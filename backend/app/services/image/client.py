from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx

from app.core.config import Settings, get_settings, profile_api_key, profile_base_url, profile_model
from app.core.profiles import IMAGE_PROFILES, require_profile
from app.services.artifacts import output_path, put_bytes, safe_name, write_b64, write_bytes
from app.services.http import join_url, request
from app.services.mode_factory import resolve_slots
from app.services.reapi.client import ReapiClient
from app.services.reapi.params import (
    FLUX_RATIOS,
    NANO_RATIOS,
    flux_resolution,
    http_urls,
    image_family,
    image_resolution_tier,
    nearest_aspect_ratio,
)


@dataclass
class ImageResult:
    image_path: str
    provider: str
    model: str
    prompt: str
    resolution: str = "1024x1024"
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "prompt": self.prompt,
            "image_path": self.image_path,
            "resolution": self.resolution,
            "provider": self.provider,
            "model": self.model,
            **self.extra,
        }


def _save_from_response(provider: str, prompt: str, payload: dict, project_id: str = "shared") -> str:
    data = payload.get("data") or []
    if not data:
        raise RuntimeError(f"{provider} image response missing data: {payload}")
    item = data[0]
    raw = b""
    if item.get("b64_json"):
        import base64

        raw = base64.b64decode(item["b64_json"])
    else:
        url = item.get("url")
        if not url:
            raise RuntimeError(f"{provider} image response had no b64_json or url")
        parsed = urlparse(url)
        if parsed.scheme in ("http", "https"):
            response = httpx.get(url, timeout=60.0)
            response.raise_for_status()
            raw = response.content
        else:
            raw = Path(url).read_bytes()
    stored = put_bytes(
        raw,
        project_id=project_id,
        kind="still",
        filename=f"{safe_name(prompt)}_{provider}.png",
        content_type="image/png",
    )
    return stored.key


def _openai_images(
    *,
    base_url: str,
    api_key: Optional[str],
    model: str,
    prompt: str,
    size: str,
    provider: str,
    extra_headers: Optional[dict] = None,
    timeout: float = 180.0,
    image_url: Optional[str] = None,
    project_id: str = "shared",
) -> ImageResult:
    body: dict = {"model": model, "prompt": prompt, "n": 1, "size": size}
    path = "images/edits" if image_url else "images/generations"
    if image_url:
        body["image"] = image_url
    response = request(
        "POST",
        join_url(base_url, path),
        api_key=api_key,
        json=body,
        headers=extra_headers,
        timeout=timeout,
    )
    dest = _save_from_response(provider, prompt, response.json(), project_id=project_id)
    return ImageResult(
        image_path=dest,
        provider=provider,
        model=model,
        prompt=prompt,
        resolution=size,
    )


def reapi_image_body(
    *,
    model: str,
    prompt: str,
    size: str,
    image_url: Optional[str] = None,
    image_urls: Optional[list[str]] = None,
    resolution: str = "1k",
    quality: Optional[str] = None,
) -> tuple[dict, list[str]]:
    """Build a POST /images/generations body. Returns (body, ignored refs)."""
    family = image_family(model)
    body: dict = {"model": model, "prompt": prompt}
    urls = [item for item in (image_urls or []) if item]
    if image_url:
        urls.append(image_url)
    refs, ignored = http_urls(urls)
    if family == "gpt_image":
        body["size"] = size or "1024x1024"
        if quality:
            body["quality"] = quality
        if refs:
            body["image_urls"] = refs
    elif family == "nano":
        body["aspect_ratio"] = nearest_aspect_ratio(size, NANO_RATIOS)
        body["resolution"] = image_resolution_tier(resolution, case="lower")
        if refs:
            body["image_urls"] = refs
    elif family == "flux":
        body["aspect_ratio"] = nearest_aspect_ratio(size, FLUX_RATIOS)
        body["resolution"] = flux_resolution(resolution)
        if refs:
            body["input_urls"] = refs
    elif family == "seedream":
        body["size"] = size or "2K"
        if len(refs) == 1:
            body["image"] = refs[0]
        elif refs:
            body["image"] = refs
    else:
        if size:
            body["size"] = size
        if refs:
            body["image_urls"] = refs
    return body, ignored


def _public_or_original(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    from app.services.storage.store import public_url

    return public_url(value) or value


def _reapi_image(
    *,
    prompt: str,
    model: str,
    api_key: Optional[str],
    size: str,
    image_url: Optional[str],
    project_id: str,
    settings: Settings,
    quality: Optional[str] = None,
    image_urls: Optional[list[str]] = None,
) -> ImageResult:
    if not api_key:
        raise RuntimeError("REAPI_API_KEY or REAPI_KEY is required for reapi")
    body, ignored = reapi_image_body(
        model=model,
        prompt=prompt,
        size=size,
        image_url=_public_or_original(image_url),
        image_urls=[_public_or_original(item) or item for item in (image_urls or [])],
        resolution=settings.reapi_image_resolution,
        quality=quality if quality is not None else settings.reapi_image_quality,
    )
    result = ReapiClient(
        profile_base_url("image", "reapi", settings),
        api_key,
        poll_interval=settings.reapi_poll_interval,
    ).run(
        "images/generations",
        body,
        kind="image",
        timeout=settings.reapi_image_timeout,
    )
    stored = put_bytes(
        result.data,
        project_id=project_id,
        kind="still",
        filename=f"{safe_name(prompt)}_reapi.{result.extension}",
        content_type=result.content_type or f"image/{result.extension}",
    )
    extra = {
        "task_id": result.task_id,
        "credits": result.credits,
        "source_url": result.urls[0],
    }
    if ignored:
        extra["ignored_image_url"] = ignored[0]
        extra["note"] = "reAPI only accepts public HTTP(S) reference URLs"
    return ImageResult(stored.key, "reapi", model, prompt, size, extra=extra)


def _nano_banana(prompt: str, model: str, api_key: Optional[str], size: str, project_id: str = "shared") -> ImageResult:
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY or GOOGLE_API_KEY is required for nano_banana_2")
    from app.services.google.client import generate_studio_image

    raw = generate_studio_image(api_key, model, prompt, size)
    stored = put_bytes(
        raw,
        project_id=project_id,
        kind="still",
        filename=f"{safe_name(prompt)}_nano_banana.png",
        content_type="image/png",
    )
    return ImageResult(stored.key, "nano_banana_2", model, prompt, size)


def _comfy_image(base_url: str, prompt: str, size: str) -> ImageResult:
    """Queue a txt2img job. Requires a workflow at workflows/txt2img.json when not mocked."""
    dest = output_path("references", f"{safe_name(prompt)}_comfy.png")
    workflow_path = Path("workflows/txt2img.json")
    if not workflow_path.exists():
        raise RuntimeError(
            "ComfyUI image generation needs backend/workflows/txt2img.json. "
            "Set IMAGE_PROVIDER=vllm_omni, reapi, nano_banana_2, or gpt_image_2, or add a Comfy workflow."
        )
    import json

    workflow = json.loads(workflow_path.read_text())
    response = request(
        "POST",
        join_url(base_url, "prompt"),
        json={"prompt": workflow},
        timeout=30.0,
    )
    prompt_id = response.json().get("prompt_id")
    return ImageResult(
        image_path=str(dest),
        provider="comfyui",
        model="comfyui",
        prompt=prompt,
        resolution=size,
        extra={"prompt_id": prompt_id, "pending": True},
    )


class ImageClient:
    def __init__(self, provider: str, mode: str = "hybrid", model: Optional[str] = None):
        self.provider = provider
        self.mode = mode
        self.model = model
        self.settings = get_settings()

    def generate(
        self,
        prompt: str,
        *,
        size: str = "1024x1024",
        image_url: Optional[str] = None,
        image_urls: Optional[list[str]] = None,
        project_id: str = "shared",
        quality: Optional[str] = None,
    ) -> ImageResult:
        require_profile(IMAGE_PROFILES, self.provider, "image")
        model = self.model or profile_model("image", self.provider, self.settings)
        base_url = profile_base_url("image", self.provider, self.settings)
        api_key = profile_api_key("image", self.provider, self.settings)

        if self.provider == "reapi":
            return _reapi_image(
                prompt=prompt,
                model=model,
                api_key=api_key,
                size=size,
                image_url=image_url,
                image_urls=image_urls,
                project_id=project_id,
                settings=self.settings,
                quality=quality,
            )
        if self.provider in ("vllm_omni", "sglang_diffusion"):
            return _openai_images(
                base_url=base_url,
                api_key=api_key,
                model=model,
                prompt=prompt,
                size=size,
                provider=self.provider,
                project_id=project_id,
            )
        if self.provider == "gpt_image_2":
            return _openai_images(
                base_url=base_url,
                api_key=api_key,
                model=model,
                prompt=prompt,
                size=size,
                provider=self.provider,
                image_url=image_url,
                project_id=project_id,
            )
        if self.provider == "nano_banana_2":
            result = _nano_banana(prompt, model, api_key, size, project_id=project_id)
            if image_url:
                result.extra["ignored_image_url"] = image_url
                result.extra["note"] = "nano_banana_2 is text-to-image; use gpt_image_2 for reference edits"
            return result
        if self.provider == "comfyui":
            return _comfy_image(base_url, prompt, size)
        raise RuntimeError(f"Unsupported image provider: {self.provider}")


def get_image_client(
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> ImageClient:
    return ImageClient(provider or resolve_slots(mode).image, mode=mode, model=model)


def generate_image(
    prompt: str,
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs,
) -> ImageResult:
    return get_image_client(mode, provider=provider, model=model).generate(prompt, **kwargs)
