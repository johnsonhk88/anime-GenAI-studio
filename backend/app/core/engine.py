from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping

from app.core.config import Settings, get_settings, profile_default_model
from app.core.modes import MODE_CONFIGS, parse_mode
from app.core.profiles import IMAGE_PROFILES, LLM_PROFILES, MUSIC_PROFILES, TTS_PROFILES, VIDEO_PROFILES

KINDS = ("llm", "image", "video", "tts", "music")

_PROFILE_FIELD = {
    "llm": "llm_profile",
    "image": "image_provider",
    "video": "video_provider",
    "tts": "tts_profile",
    "music": "music_profile",
}
_MODEL_FIELD = {
    "llm": "llm_model",
    "image": "image_model",
    "video": "video_model",
    "tts": "tts_model",
    "music": "music_model",
}
_CATALOG = {
    "llm": LLM_PROFILES,
    "image": IMAGE_PROFILES,
    "video": VIDEO_PROFILES,
    "tts": TTS_PROFILES,
    "music": MUSIC_PROFILES,
}


@dataclass(frozen=True)
class EngineSlot:
    profile: str
    model: str
    source: str
    model_source: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Engine:
    mode: str
    llm: EngineSlot
    image: EngineSlot
    video: EngineSlot
    tts: EngineSlot
    music: EngineSlot

    def to_dict(self) -> dict:
        return {"mode": self.mode, **{kind: getattr(self, kind).to_dict() for kind in KINDS}}


def _env_profile(kind: str, settings: Settings) -> str:
    if kind == "tts" and not settings.tts_enabled:
        return "none"
    attr = {
        "llm": "llm_profile",
        "image": "image_provider",
        "video": "video_provider",
        "tts": "tts_profile",
        "music": "music_profile",
    }[kind]
    return (getattr(settings, attr) or "").strip()


def _env_model(kind: str, settings: Settings) -> str:
    if kind == "tts" and not settings.tts_enabled:
        return ""
    attr = {
        "llm": "llm_model",
        "image": "image_model",
        "video": "video_model",
        "tts": "tts_model",
        "music": "music_model",
    }[kind]
    return (getattr(settings, attr) or "").strip()


def _default_model(kind: str, profile: str, settings: Settings) -> str:
    if kind == "video" and profile == "seedance_2.5":
        return (settings.seedance_model or profile_default_model(kind, profile)).strip()
    return profile_default_model(kind, profile)


def resolve_engine(
    mode: str,
    overrides: Mapping[str, str] | None = None,
    settings: Settings | None = None,
) -> Engine:
    """Resolve one engine bundle.

    Precedence per slot: explicit project value, then environment override,
    then the mode default. A project-pinned provider without a model uses
    that provider's default model, so a global model override cannot leak
    across providers.
    """
    settings = settings or get_settings()
    normalized = parse_mode(mode or "hybrid").value
    defaults = MODE_CONFIGS[parse_mode(normalized)]
    values = overrides or {}
    slots: dict[str, EngineSlot] = {}

    for kind in KINDS:
        catalog = _CATALOG[kind]
        project_profile = str(values.get(_PROFILE_FIELD[kind]) or "").strip()
        project_model = str(values.get(_MODEL_FIELD[kind]) or "").strip()
        if project_profile and project_profile not in catalog:
            project_profile = ""

        env_profile = _env_profile(kind, settings)
        env_model = _env_model(kind, settings)

        if kind == "tts" and not settings.tts_enabled:
            project_profile = ""
            project_model = ""

        if project_profile:
            profile = project_profile
            profile_source = "project"
        elif env_profile:
            profile = env_profile
            profile_source = "env"
        else:
            profile = defaults[kind]
            profile_source = "mode"

        if project_model:
            model = project_model
            model_source = "project"
        elif project_profile:
            model = _default_model(kind, profile, settings)
            model_source = "project"
        elif env_model:
            # A model-only env override still applies to the mode's provider,
            # matching the pre-project-pin behavior.
            model = env_model
            model_source = "env"
        else:
            model = _default_model(kind, profile, settings)
            model_source = "mode" if not env_profile else "env"

        slots[kind] = EngineSlot(
            profile=profile,
            model=model,
            source=profile_source,
            model_source=model_source,
        )

    return Engine(mode=normalized, **slots)
