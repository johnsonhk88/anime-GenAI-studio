from __future__ import annotations

import time

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings, profile_api_key, profile_base_url
from app.core.modes import MODE_CONFIGS, ExecutionMode
from app.core.profiles import IMAGE_PROFILES, LLM_PROFILES, MUSIC_PROFILES, TTS_PROFILES, VIDEO_PROFILES
from app.services.http import join_url
from app.services.reapi.params import reapi_slot

router = APIRouter(prefix="/api")

CATALOGS = {
    "llm": LLM_PROFILES,
    "image": IMAGE_PROFILES,
    "video": VIDEO_PROFILES,
    "tts": TTS_PROFILES,
    "music": MUSIC_PROFILES,
}

CURATED_MODELS = {
    ("image", "reapi"): [
        "gpt-image-2.5-flare",
        "nano-banana-2.1",
        "flux-2",
        "doubao-seedream-5-5",
    ],
    ("video", "reapi"): [
        "doubao-seedance-2.0-fast-face",
        "wan3.0-video",
        "gemini-omni",
    ],
    ("tts", "reapi"): ["speech-2.8-turbo"],
    ("music", "reapi"): [
        "suno-music",
        "suno-sounds",
        "mureka-v9-song",
        "seed-audio-1-5-text-to-audio",
    ],
    ("image", "nano_banana_2"): [
        "gemini-3.1-flash-lite-image",
        "gemini-3.1-flash-image",
    ],
    ("video", "gemini_omni"): [
        "gemini-omni-flash-preview",
        "gemini-omni-1.2-flash",
    ],
    ("video", "seedance_2.5"): ["bytedance/seedance-2.5"],
    ("image", "gpt_image_2"): ["gpt-image-2"],
    ("tts", "openai_speech"): ["gpt-4o-mini-tts"],
}


def _profile_payload(kind: str, profile, settings) -> dict:
    ready = True
    if profile.api_key_env:
        ready = bool(profile_api_key(kind, profile.id, settings))
    return {
        "id": profile.id,
        "local": profile.local,
        "default_model": profile.default_model,
        "api_key_env": profile.api_key_env,
        "ready": ready,
        "implemented": profile.id != "veo",
        "notes": profile.notes,
    }


def _models_payload(kind: str, profile_id: str, models: list[str], source: str, error: str = "") -> dict:
    ordered = []
    for model in models:
        model = (model or "").strip()
        if model and model not in ordered:
            ordered.append(model)
    return {
        "kind": kind,
        "profile": profile_id,
        "models": ordered,
        "source": source,
        "error": error,
    }


_CACHE: dict[tuple[str, str], tuple[float, list[str], str]] = {}
_CACHE_TTL = 300.0
_REAPI_ENUM: tuple[float, list[str]] = (0.0, [])


def _matches_kind(item: dict, kind: str, profile_id: str) -> bool:
    if profile_id != "openrouter":
        return True
    outputs = ((item.get("architecture") or {}).get("output_modalities")) or []
    if not outputs:
        return kind == "llm"
    wanted = {"llm": "text", "image": "image", "video": "video", "tts": "audio", "music": "audio"}.get(kind, "text")
    return wanted in outputs


def _openai_models(kind: str, profile_id: str) -> tuple[list[str], str]:
    settings = get_settings()
    base = profile_base_url(kind, profile_id, settings)
    if not base:
        return [], ""
    key = profile_api_key(kind, profile_id, settings)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        with httpx.Client(timeout=8.0) as client:
            response = client.get(join_url(base, "models"), headers=headers)
            response.raise_for_status()
            data = response.json().get("data") or []
    except Exception as exc:
        return [], str(exc)
    models = []
    for item in data:
        if not isinstance(item, dict) or not _matches_kind(item, kind, profile_id):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id or model_id.endswith((":batch", ":tee")):
            continue
        models.append(model_id)
    return sorted(set(models)), ""


def _reapi_enum() -> tuple[list[str], str]:
    global _REAPI_ENUM
    fetched, cached = _REAPI_ENUM
    if cached and time.monotonic() - fetched < _CACHE_TTL:
        return cached, ""
    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.get("https://api.reapi.ai/openapi.json")
            response.raise_for_status()
            spec = response.json()
        enum = (
            spec["paths"]["/images/generations"]["post"]["requestBody"]["content"]["application/json"]["schema"][
                "properties"
            ]["model"]["enum"]
        )
    except Exception as exc:
        return [], str(exc)
    models = [str(item).strip() for item in enum if str(item).strip()]
    _REAPI_ENUM = (time.monotonic(), models)
    return models, ""


def _reapi_models(kind: str) -> tuple[list[str], str]:
    models, error = _reapi_enum()
    if not models:
        return [], error or "reAPI has no /models endpoint and the OpenAPI catalog was unavailable"
    return sorted(model for model in models if reapi_slot(model) == kind), ""


def provider_catalog(kind: str, profile_id: str) -> tuple[list[str], str, str]:
    """Model ids for one provider. source is models, openapi, or empty on failure."""
    key = (kind, profile_id)
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < _CACHE_TTL:
        return hit[1], hit[2], ""
    if profile_id == "reapi":
        models, error = _reapi_models(kind)
        source = "openapi"
    elif profile_id in {"comfyui", "comfy_tts", "minimax_h3", "ltx_2.5", "none", "veo"}:
        return [], "", ""
    else:
        models, error = _openai_models(kind, profile_id)
        source = "models"
    if models:
        _CACHE[key] = (time.monotonic(), models, source)
        return models, source, ""
    return [], "", error


@router.get("/engines")
def list_engines():
    settings = get_settings()
    return {
        "default_mode": settings.default_mode,
        "mock_providers": settings.mock_providers,
        "modes": {mode.value: MODE_CONFIGS[mode] for mode in ExecutionMode},
        "slots": {
            kind: [
                _profile_payload(kind, profile, settings)
                for profile in sorted(catalog.values(), key=lambda item: item.id)
            ]
            for kind, catalog in CATALOGS.items()
        },
    }


@router.get("/engines/{kind}/{profile_id}/models")
def list_engine_models(kind: str, profile_id: str, q: str = Query(default="")):
    """Search the provider catalog.

    OpenAI-compatible providers use their ``GET /models`` endpoint.
    reAPI has no ``/models`` route, so its wire ids come from the OpenAPI
    model enum, filtered to this slot. ``q`` is a case-insensitive substring.
    """
    if kind not in CATALOGS:
        raise HTTPException(404, "unknown engine kind")
    if profile_id not in CATALOGS[kind]:
        raise HTTPException(404, "unknown engine profile")
    profile = CATALOGS[kind][profile_id]
    if profile.id == "veo":
        raise HTTPException(422, "engine profile is not implemented")

    live, source, error = provider_catalog(kind, profile_id)
    if live:
        models = live
    else:
        models = list(CURATED_MODELS.get((kind, profile_id), []))
        source = "curated" if models else "default"
        if profile.default_model and profile.default_model not in models:
            models.insert(0, profile.default_model)
    needle = q.strip().lower()
    if needle:
        models = [model for model in models if needle in model.lower()]
    return _models_payload(kind, profile_id, models, source, error)
