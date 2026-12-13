"""Tests for configuration and settings."""

import pytest

from app.core.config import (
    ConfigurationError,
    Settings,
    get_settings,
    profile_api_key,
    profile_base_url,
    reset_settings,
)
from app.core.profiles import LLM_PROFILES


class TestSettings:
    def test_default_values(self, monkeypatch):
        monkeypatch.delenv("DEFAULT_MODE", raising=False)
        monkeypatch.delenv("LLM_PROFILE", raising=False)
        monkeypatch.delenv("MOCK_PROVIDERS", raising=False)
        settings = Settings(_env_file=None)
        assert settings.default_mode == "hybrid"
        assert settings.max_pipeline_iterations == 3
        assert settings.mock_providers is False
        assert settings.llm_profile is None
        assert settings.seedance_backend == "openrouter"
        assert settings.langsmith_tracing is False
        assert settings.queue_backend == "inline"
        assert settings.queue_name == "workflow"
        assert settings.db_schema == "public"
        assert settings.redis_host == "127.0.0.1"
        assert settings.storage_backend == "local"

    def test_sqlalchemy_url_from_parts(self, monkeypatch):
        monkeypatch.delenv("DB_ENGINE", raising=False)
        settings = Settings(
            _env_file=None,
            db_engine="postgresql",
            db_host="db.internal",
            db_port=5433,
            db_name="films",
            db_user="cutter",
            db_password="p@ss/word",
        )
        assert settings.sqlalchemy_url() == "postgresql+psycopg2://cutter:p%40ss%2Fword@db.internal:5433/films"

    def test_redis_connection_url_tls_and_auth(self, monkeypatch):
        settings = Settings(
            _env_file=None,
            redis_host="redis.internal",
            redis_port=6380,
            redis_db=2,
            redis_password="s3cret",
            redis_tls_enable=True,
        )
        assert settings.redis_connection_url() == "rediss://:s3cret@redis.internal:6380/2"

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("DEFAULT_MODE", "local")
        monkeypatch.setenv("MAX_PIPELINE_ITERATIONS", "5")
        monkeypatch.setenv("LLM_PROFILE", "vllm")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        settings = Settings(_env_file=None)
        assert settings.default_mode == "local"
        assert settings.max_pipeline_iterations == 5
        assert settings.llm_profile == "vllm"
        assert settings.mock_providers is True

    def test_api_key_fields_are_optional(self, monkeypatch):
        settings = Settings(_env_file=None)
        assert settings.gemini_api_key is None
        assert settings.google_api_key is None
        assert settings.openai_api_key is None
        assert settings.openrouter_api_key is None


class TestLlmProfiles:
    def test_lmstudio_no_key_needed(self):
        assert LLM_PROFILES["lmstudio"].api_key_env is None
        assert LLM_PROFILES["vllm"].api_key_env is None
        assert LLM_PROFILES["sglang"].api_key_env is None

    def test_openrouter_needs_key(self):
        assert LLM_PROFILES["openrouter"].api_key_env == "OPENROUTER_API_KEY"

    def test_openrouter_default_model(self):
        assert LLM_PROFILES["openrouter"].default_model == "deepseek/deepseek-v4.1-flash"

    def test_grok_needs_key(self):
        assert LLM_PROFILES["grok"].api_key_env == "XAI_API_KEY"

    def test_local_and_cloud_catalog(self):
        local = {k for k, v in LLM_PROFILES.items() if v.local}
        cloud = {k for k, v in LLM_PROFILES.items() if not v.local}
        assert {"lmstudio", "vllm", "sglang", "strata"}.issubset(local)
        assert {"openrouter", "grok", "opencode_go", "github_copilot"} == cloud


class TestGetSettings:
    @pytest.fixture(autouse=True)
    def reset_cache(self):
        reset_settings()
        yield
        reset_settings()

    def test_local_mode_no_key_needed(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "local")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.delenv("LLM_PROFILE", raising=False)
        monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
        monkeypatch.delenv("VIDEO_PROVIDER", raising=False)
        reset_settings()
        settings = get_settings()
        assert settings.default_mode == "local"

    def test_raises_on_missing_api_key(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "local")
        monkeypatch.setenv("LLM_PROFILE", "openrouter")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        reset_settings()
        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "Missing API Key" in str(exc_info.value)
        assert "OPENROUTER_API_KEY" in str(exc_info.value)

    def test_cloud_mode_requires_reapi_key(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        monkeypatch.delenv("REAPI_API_KEY", raising=False)
        monkeypatch.delenv("REAPI_KEY", raising=False)
        monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
        monkeypatch.delenv("VIDEO_PROVIDER", raising=False)
        monkeypatch.delenv("TTS_PROFILE", raising=False)
        reset_settings()
        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        message = str(exc_info.value)
        assert "REAPI_API_KEY" in message
        assert "REAPI_KEY" in message

    def test_cloud_mode_accepts_reapi_key(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        monkeypatch.setenv("REAPI_API_KEY", "sk-reapi-test")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
        monkeypatch.delenv("VIDEO_PROVIDER", raising=False)
        monkeypatch.delenv("TTS_PROFILE", raising=False)
        reset_settings()
        settings = get_settings()
        assert profile_api_key("image", "reapi", settings) == "sk-reapi-test"
        assert profile_api_key("video", "reapi", settings) == "sk-reapi-test"
        assert profile_api_key("tts", "reapi", settings) == "sk-reapi-test"
        assert profile_base_url("image", "reapi", settings) == "https://api.reapi.ai/v1"

    def test_reapi_key_alias(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        monkeypatch.delenv("REAPI_API_KEY", raising=False)
        monkeypatch.setenv("REAPI_KEY", "sk-alias-test")
        reset_settings()
        settings = get_settings()
        assert profile_api_key("video", "reapi", settings) == "sk-alias-test"

    def test_google_image_override_still_requires_google_key(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        monkeypatch.setenv("REAPI_API_KEY", "sk-reapi-test")
        monkeypatch.setenv("IMAGE_PROVIDER", "nano_banana_2")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        reset_settings()
        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "GEMINI_API_KEY" in str(exc_info.value)

    def test_google_override_uses_gemini_key(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "false")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        monkeypatch.setenv("IMAGE_PROVIDER", "nano_banana_2")
        monkeypatch.setenv("VIDEO_PROVIDER", "gemini_omni")
        monkeypatch.setenv("TTS_PROFILE", "none")
        monkeypatch.setenv("MUSIC_PROFILE", "none")
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("REAPI_API_KEY", raising=False)
        reset_settings()
        settings = get_settings()
        assert profile_api_key("image", "nano_banana_2", settings) == "gemini-test"
        assert profile_api_key("video", "gemini_omni", settings) == "gemini-test"

    def test_gemini_key_wins_over_google_key(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
        monkeypatch.setenv("GOOGLE_API_KEY", "google-test")
        reset_settings()
        settings = get_settings()
        assert profile_api_key("image", "nano_banana_2", settings) == "gemini-test"

    def test_google_key_used_when_gemini_absent(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.setenv("GOOGLE_API_KEY", "google-test")
        reset_settings()
        settings = get_settings()
        assert profile_api_key("video", "gemini_omni", settings) == "google-test"

    def test_mock_skips_key_check(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        reset_settings()
        settings = get_settings()
        assert settings.mock_providers is True

    def test_rejects_redis_cluster_with_bullmq(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        monkeypatch.setenv("QUEUE_BACKEND", "bullmq")
        monkeypatch.setenv("REDIS_CLUSTER_MODE", "true")
        reset_settings()
        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "REDIS_CLUSTER_MODE" in str(exc_info.value)

    def test_rejects_unknown_queue_backend(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        monkeypatch.setenv("QUEUE_BACKEND", "celery")
        reset_settings()
        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "QUEUE_BACKEND" in str(exc_info.value)

    def test_caches_settings_instance(self, monkeypatch):
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        reset_settings()
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

    def test_agent_model_alias(self, monkeypatch):
        monkeypatch.chdir("/tmp")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        monkeypatch.setenv("AGENT_MODEL", "sglang:qwen-small")
        monkeypatch.delenv("LLM_PROFILE", raising=False)
        monkeypatch.delenv("LLM_MODEL", raising=False)
        reset_settings()
        settings = get_settings()
        assert settings.llm_profile == "sglang"
        assert settings.llm_model == "qwen-small"


class TestConfigurationError:
    def test_is_exception(self):
        assert issubclass(ConfigurationError, Exception)

    def test_can_be_raised(self):
        with pytest.raises(ConfigurationError):
            raise ConfigurationError("test error")
