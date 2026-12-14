from __future__ import annotations

import json
import os
import re
from typing import Optional
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings

from app.core.modes import resolve_mode_slots
from app.core.profiles import (
    IMAGE_PROFILES,
    LLM_PROFILES,
    SEEDANCE_BACKENDS,
    MUSIC_PROFILES,
    TTS_PROFILES,
    VIDEO_PROFILES,
)

_settings_instance: Optional["Settings"] = None


class ConfigurationError(Exception):
    pass


class Settings(BaseSettings):
    default_mode: str = "hybrid"
    max_pipeline_iterations: int = 3
    mock_providers: bool = False
    output_dir: str = "./data/outputs"

    # Optional per-slot overrides (None = use MODE_CONFIGS for the active mode)
    llm_profile: Optional[str] = None
    llm_model: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None
    agent_model: Optional[str] = None  # deprecated alias for llm_model

    image_provider: Optional[str] = None
    image_model: Optional[str] = None
    video_provider: Optional[str] = None
    video_model: Optional[str] = None
    tts_profile: Optional[str] = None
    tts_model: Optional[str] = None
    tts_enabled: bool = True
    music_profile: Optional[str] = None
    music_model: Optional[str] = None

    seedance_backend: str = "openrouter"
    seedance_base_url: Optional[str] = None
    seedance_api_key: Optional[str] = None
    seedance_model: str = "bytedance/seedance-2.5"

    reapi_base_url: str = "https://api.reapi.ai/v1"
    reapi_api_key: Optional[str] = None
    reapi_poll_interval: float = 3.0
    reapi_image_timeout: float = 300.0
    reapi_video_timeout: float = 900.0
    reapi_audio_timeout: float = 300.0
    reapi_tts_voice: str = "English_Trustworthy_Man"
    reapi_tts_voice_map: str = ""
    reapi_image_resolution: str = "1k"
    reapi_image_quality: Optional[str] = None
    reapi_video_resolution: Optional[str] = None

    # Engine URLs
    lmstudio_base_url: str = "http://127.0.0.1:1234/v1"
    vllm_base_url: str = "http://127.0.0.1:8000/v1"
    vllm_omni_base_url: str = "http://127.0.0.1:8091/v1"
    sglang_base_url: str = "http://127.0.0.1:30000/v1"
    sglang_diffusion_base_url: str = "http://127.0.0.1:30000/v1"
    strata_base_url: str = "http://127.0.0.1:8080/v1"
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    comfyui_base_url: str = "http://127.0.0.1:8188"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    grok_base_url: str = "https://api.x.ai/v1"
    opencode_go_base_url: str = "https://opencode.ai/zen/v1"
    github_copilot_base_url: str = "https://api.githubcopilot.com"

    # Keys
    openrouter_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    xai_api_key: Optional[str] = None
    opencode_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    google_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    github_token: Optional[str] = None
    strata_api_key: Optional[str] = None
    api_key: Optional[str] = None  # generic / Strata fallback

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Postgres (sqlalchemy URL is built internally — not an env var)
    # db_engine=sqlite is test-only; do not set it in .env
    db_engine: str = "postgresql"
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "anime_workflow"
    db_user: str = "anime"
    db_password: str = "anime"
    db_schema: str = "public"

    # Job queue: inline (in-process) | bullmq (Redis worker)
    queue_backend: str = "inline"
    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    redis_db: int = 0
    redis_username: str = ""
    redis_password: str = ""
    redis_cluster_mode: bool = False
    redis_tls_enable: bool = False
    redis_tls_ca_file: Optional[str] = None
    redis_tls_cert_file: Optional[str] = None
    redis_tls_key_file: Optional[str] = None
    redis_tls_skip_verify: bool = False
    queue_name: str = "workflow"
    queue_concurrency: int = 1
    queue_attempts: int = 3

    storage_backend: str = "local"
    s3_endpoint_url: Optional[str] = None
    s3_bucket: str = "anime-workflow"
    s3_access_key: Optional[str] = None
    s3_secret_key: Optional[str] = None
    s3_region: str = "us-east-1"
    s3_public_base_url: Optional[str] = None
    # Quick tunnel for cloud reference stills. Local image/video engines do not use it.
    cloudflared_tunnel: bool = False
    cloudflared_bin: str = "cloudflared"

    langsmith_tracing: bool = False
    langsmith_api_key: Optional[str] = None

    # Backward-compat aliases used by older .env files
    lm_studio_base_url: Optional[str] = None

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def lmstudio_url(self) -> str:
        return self.lm_studio_base_url or self.lmstudio_base_url

    def sqlalchemy_url(self) -> str:
        engine = (self.db_engine or "postgresql").lower()
        if engine == "sqlite":
            name = self.db_name or "./data/workflow.db"
            if name == ":memory:":
                return "sqlite:///:memory:"
            return f"sqlite:///{name}"
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_password or "")
        return (
            f"postgresql+psycopg2://{user}:{password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    def redis_connection_url(self) -> str:
        scheme = "rediss" if self.redis_tls_enable else "redis"
        auth = ""
        if self.redis_username and self.redis_password:
            auth = f"{quote_plus(self.redis_username)}:{quote_plus(self.redis_password)}@"
        elif self.redis_password:
            auth = f":{quote_plus(self.redis_password)}@"
        return f"{scheme}://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    def redis_kwargs(self) -> dict:
        kwargs: dict = {
            "host": self.redis_host,
            "port": self.redis_port,
            "db": self.redis_db,
            "socket_connect_timeout": 1,
        }
        if self.redis_username:
            kwargs["username"] = self.redis_username
        if self.redis_password:
            kwargs["password"] = self.redis_password
        if self.redis_tls_enable:
            import ssl

            kwargs["ssl"] = True
            kwargs["ssl_cert_reqs"] = ssl.CERT_NONE if self.redis_tls_skip_verify else ssl.CERT_REQUIRED
            if self.redis_tls_ca_file:
                kwargs["ssl_ca_certs"] = self.redis_tls_ca_file
            if self.redis_tls_cert_file:
                kwargs["ssl_certfile"] = self.redis_tls_cert_file
            if self.redis_tls_key_file:
                kwargs["ssl_keyfile"] = self.redis_tls_key_file
        return kwargs


def reset_settings() -> None:
    global _settings_instance
    _settings_instance = None
    try:
        from app.services.storage.store import reset_store

        reset_store()
    except Exception:
        pass


def _env_or_attr(settings: Settings, env_var: str) -> Optional[str]:
    attr = env_var.lower()
    return getattr(settings, attr, None) or os.environ.get(env_var) or None


def _key_for_profile(settings: Settings, env_var: str | None) -> Optional[str]:
    if not env_var:
        return None
    if env_var == "GOOGLE_API_KEY":
        # Notebook order: GEMINI_API_KEY wins when both are set.
        gemini = (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
        if gemini:
            return gemini
        google = (settings.google_api_key or os.environ.get("GOOGLE_API_KEY") or "").strip()
        return google or None
    value = _env_or_attr(settings, env_var)
    if value:
        return value
    if env_var == "STRATA_API_KEY":
        return settings.strata_api_key or settings.api_key or os.environ.get("API_KEY")
    if env_var == "XAI_API_KEY":
        return settings.xai_api_key or os.environ.get("GROK_API_KEY")
    if env_var == "GITHUB_TOKEN":
        return settings.github_token or os.environ.get("COPILOT_API_KEY")
    if env_var == "OPENCODE_API_KEY":
        return settings.opencode_api_key or os.environ.get("OPENCODE_GO_API_KEY")
    if env_var == "REAPI_API_KEY":
        alias = (os.environ.get("REAPI_KEY") or "").strip()
        return alias or None
    return None


def _missing_key_error(profile_id: str, env_var: str) -> ConfigurationError:
    label = {
        "GOOGLE_API_KEY": "GEMINI_API_KEY or GOOGLE_API_KEY",
        "REAPI_API_KEY": "REAPI_API_KEY or REAPI_KEY",
    }.get(env_var, env_var)
    return ConfigurationError(
        f"\n{'=' * 70}\n"
        f"  Missing API Key for profile '{profile_id}'\n"
        f"\n"
        f"  Set the {label} environment variable, or set MOCK_PROVIDERS=true\n"
        f"  for local dry-runs without calling real providers.\n"
        f"\n"
        f"  Quick start:\n"
        f"    cp backend/.env.example backend/.env\n"
        f"    # Then edit backend/.env and add your API key\n"
        f"{'=' * 70}\n"
    )


def _apply_agent_model_alias(settings: Settings) -> None:
    """AGENT_MODEL=profile:model still works as a convenience alias."""
    raw = settings.agent_model
    if not raw:
        return
    if ":" in raw:
        profile, model = raw.split(":", 1)
        aliases = {"lm_studio": "lmstudio", "google_genai": "openrouter"}
        profile = aliases.get(profile, profile)
        if settings.llm_profile is None and profile in LLM_PROFILES:
            settings.llm_profile = profile
        if not settings.llm_model:
            settings.llm_model = model
    elif not settings.llm_model:
        settings.llm_model = raw


def _validate_settings(settings: Settings) -> None:
    backend = (settings.seedance_backend or "openrouter").lower()
    if backend not in SEEDANCE_BACKENDS:
        raise ConfigurationError(
            f"SEEDANCE_BACKEND must be one of {SEEDANCE_BACKENDS}, got '{settings.seedance_backend}'"
        )
    settings.seedance_backend = backend

    queue_backend = (settings.queue_backend or "inline").lower()
    if queue_backend not in {"inline", "bullmq"}:
        raise ConfigurationError(
            f"QUEUE_BACKEND must be 'inline' or 'bullmq', got '{settings.queue_backend}'"
        )
    settings.queue_backend = queue_backend
    if settings.queue_concurrency < 1:
        raise ConfigurationError("QUEUE_CONCURRENCY must be >= 1")
    if settings.queue_attempts < 1:
        raise ConfigurationError("QUEUE_ATTEMPTS must be >= 1")

    _validate_database(settings)
    _validate_redis(settings)
    _validate_storage(settings)
    _validate_reapi(settings)

    if settings.mock_providers:
        return

    slots = resolve_mode_slots(
        settings.default_mode,
        llm=settings.llm_profile,
        image=settings.image_provider,
        video=settings.video_provider,
        tts=settings.tts_profile if settings.tts_enabled else "none",
        music=settings.music_profile,
    )
    catalogs = (
        (slots.llm, LLM_PROFILES, "llm"),
        (slots.image, IMAGE_PROFILES, "image"),
        (slots.video, VIDEO_PROFILES, "video"),
        (slots.tts, TTS_PROFILES, "tts"),
        (slots.music, MUSIC_PROFILES, "music"),
    )
    for profile_id, catalog, kind in catalogs:
        profile = catalog.get(profile_id)
        if profile is None:
            known = ", ".join(sorted(catalog))
            raise ConfigurationError(
                f"Unknown {kind} profile '{profile_id}'. Known: {known}"
            )
        if profile.api_key_env and not _key_for_profile(settings, profile.api_key_env):
            # Seedance via OpenRouter uses OPENROUTER_API_KEY; direct uses SEEDANCE_API_KEY.
            if profile.id == "seedance_2.5" and settings.seedance_backend == "direct":
                if not (settings.seedance_api_key or os.environ.get("SEEDANCE_API_KEY")):
                    raise _missing_key_error(profile.id, "SEEDANCE_API_KEY")
                if not (settings.seedance_base_url or os.environ.get("SEEDANCE_BASE_URL")):
                    raise ConfigurationError(
                        "SEEDANCE_BASE_URL is required when SEEDANCE_BACKEND=direct"
                    )
                continue
            raise _missing_key_error(profile.id, profile.api_key_env)


_SCHEMA_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_database(settings: Settings) -> None:
    engine = (settings.db_engine or "postgresql").lower()
    if engine not in {"postgresql", "sqlite"}:
        raise ConfigurationError("DB_ENGINE must be 'postgresql' or 'sqlite'")
    settings.db_engine = engine
    schema = (settings.db_schema or "public").strip()
    if not _SCHEMA_NAME.match(schema):
        raise ConfigurationError("DB_SCHEMA must be a simple identifier (letters, digits, underscore)")
    settings.db_schema = schema
    if engine == "sqlite":
        if not (settings.db_name or "").strip():
            raise ConfigurationError("DB_NAME is required when DB_ENGINE=sqlite (file path)")
        return
    if not (settings.db_host or "").strip():
        raise ConfigurationError("DB_HOST is required")
    if not (settings.db_name or "").strip():
        raise ConfigurationError("DB_NAME is required")
    if not (settings.db_user or "").strip():
        raise ConfigurationError("DB_USER is required")
    if settings.db_port < 1 or settings.db_port > 65535:
        raise ConfigurationError("DB_PORT must be 1-65535")


def _validate_redis(settings: Settings) -> None:
    if settings.redis_port < 1 or settings.redis_port > 65535:
        raise ConfigurationError("REDIS_PORT must be 1-65535")
    if settings.redis_db < 0:
        raise ConfigurationError("REDIS_DB must be >= 0")
    if settings.queue_backend != "bullmq":
        return
    if not (settings.redis_host or "").strip():
        raise ConfigurationError("REDIS_HOST is required when QUEUE_BACKEND=bullmq")
    if settings.redis_cluster_mode:
        raise ConfigurationError(
            "REDIS_CLUSTER_MODE is not supported with BullMQ in this app. Use a standalone Redis."
        )


def _validate_reapi(settings: Settings) -> None:
    if settings.reapi_poll_interval <= 0:
        raise ConfigurationError("REAPI_POLL_INTERVAL must be > 0")
    for name, value in (
        ("REAPI_IMAGE_TIMEOUT", settings.reapi_image_timeout),
        ("REAPI_VIDEO_TIMEOUT", settings.reapi_video_timeout),
        ("REAPI_AUDIO_TIMEOUT", settings.reapi_audio_timeout),
    ):
        if value < 1:
            raise ConfigurationError(f"{name} must be >= 1")
    raw_map = (settings.reapi_tts_voice_map or "").strip()
    if not raw_map:
        return
    try:
        parsed = json.loads(raw_map)
    except json.JSONDecodeError as exc:
        raise ConfigurationError("REAPI_TTS_VOICE_MAP must be a JSON object") from exc
    if not isinstance(parsed, dict):
        raise ConfigurationError("REAPI_TTS_VOICE_MAP must be a JSON object")


def _validate_storage(settings: Settings) -> None:
    backend = (settings.storage_backend or "local").lower()
    if backend not in {"local", "s3"}:
        raise ConfigurationError("STORAGE_BACKEND must be 'local' or 's3'")
    settings.storage_backend = backend
    if settings.cloudflared_tunnel and backend != "s3":
        raise ConfigurationError("CLOUDFLARED_TUNNEL requires STORAGE_BACKEND=s3")
    if backend != "s3":
        return
    if not (settings.s3_bucket or "").strip():
        raise ConfigurationError("S3_BUCKET is required when STORAGE_BACKEND=s3")
    if not (settings.s3_access_key or "").strip() or not (settings.s3_secret_key or "").strip():
        raise ConfigurationError("S3_ACCESS_KEY and S3_SECRET_KEY are required when STORAGE_BACKEND=s3")


def get_settings() -> Settings:
    global _settings_instance
    if _settings_instance is not None:
        return _settings_instance

    settings = Settings()
    _apply_agent_model_alias(settings)
    _validate_settings(settings)
    _settings_instance = settings
    return _settings_instance


def profile_base_url(kind: str, profile_id: str, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    explicit = {
        "lmstudio": settings.lmstudio_url(),
        "vllm": settings.vllm_base_url,
        "vllm_omni": settings.vllm_omni_base_url,
        "sglang": settings.sglang_base_url,
        "sglang_diffusion": settings.sglang_diffusion_base_url,
        "strata": settings.strata_base_url,
        "ollama": settings.ollama_base_url,
        "comfyui": settings.comfyui_base_url,
        "comfy_tts": settings.comfyui_base_url,
        "minimax_h3": settings.comfyui_base_url,
        "ltx_2.5": settings.comfyui_base_url,
        "reapi": settings.reapi_base_url,
        "openrouter": settings.openrouter_base_url,
        "grok": settings.grok_base_url,
        "opencode_go": settings.opencode_go_base_url,
        "github_copilot": settings.github_copilot_base_url,
        "gpt_image_2": "https://api.openai.com/v1",
        "openai_speech": "https://api.openai.com/v1",
        "nano_banana_2": "https://generativelanguage.googleapis.com/v1beta",
        "gemini_omni": "https://generativelanguage.googleapis.com/v1beta",
        "seedance_2.5": (
            settings.seedance_base_url
            or (
                settings.openrouter_base_url
                if settings.seedance_backend == "openrouter"
                else ""
            )
        ),
        "veo": "https://generativelanguage.googleapis.com/v1beta",
        "none": "",
    }
    if kind == "llm" and settings.llm_base_url:
        return settings.llm_base_url.rstrip("/")
    url = explicit.get(profile_id)
    if url:
        return url.rstrip("/")
    catalogs = {
        "llm": LLM_PROFILES,
        "image": IMAGE_PROFILES,
        "video": VIDEO_PROFILES,
        "tts": TTS_PROFILES,
        "music": MUSIC_PROFILES,
    }
    profile = catalogs[kind].get(profile_id)
    return (profile.default_base_url if profile else "").rstrip("/")


def profile_api_key(kind: str, profile_id: str, settings: Settings | None = None) -> Optional[str]:
    settings = settings or get_settings()
    if kind == "llm" and settings.llm_api_key:
        return settings.llm_api_key
    if profile_id == "seedance_2.5":
        if settings.seedance_backend == "direct":
            return settings.seedance_api_key or os.environ.get("SEEDANCE_API_KEY")
        return _key_for_profile(settings, "OPENROUTER_API_KEY")
    catalogs = {
        "llm": LLM_PROFILES,
        "image": IMAGE_PROFILES,
        "video": VIDEO_PROFILES,
        "tts": TTS_PROFILES,
        "music": MUSIC_PROFILES,
    }
    profile = catalogs[kind].get(profile_id)
    if not profile:
        return None
    return _key_for_profile(settings, profile.api_key_env)


def profile_default_model(kind: str, profile_id: str) -> str:
    """Provider default model, without any environment model override."""
    catalogs = {
        "llm": LLM_PROFILES,
        "image": IMAGE_PROFILES,
        "video": VIDEO_PROFILES,
        "tts": TTS_PROFILES,
        "music": MUSIC_PROFILES,
    }
    profile = catalogs.get(kind, {}).get(profile_id)
    return profile.default_model if profile else ""


def profile_model(kind: str, profile_id: str, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    override = {
        "llm": settings.llm_model,
        "image": settings.image_model,
        "video": settings.video_model if profile_id != "seedance_2.5" else settings.video_model or settings.seedance_model,
        "tts": settings.tts_model,
        "music": settings.music_model,
    }.get(kind)
    if override:
        return override
    catalogs = {
        "llm": LLM_PROFILES,
        "image": IMAGE_PROFILES,
        "video": VIDEO_PROFILES,
        "tts": TTS_PROFILES,
        "music": MUSIC_PROFILES,
    }
    profile = catalogs[kind].get(profile_id)
    return profile.default_model if profile else ""
