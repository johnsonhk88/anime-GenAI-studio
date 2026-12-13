"""Per-project engine resolution: project pins beat env, env beats mode."""

from __future__ import annotations

from app.core.config import reset_settings
from app.core.engine import resolve_engine


def test_mode_defaults_when_nothing_is_pinned():
    reset_settings()
    engine = resolve_engine("cloud")
    assert engine.image.profile == "reapi"
    assert engine.image.model == "gpt-image-2.5-flare"
    assert engine.image.source == "mode"
    assert engine.llm.model == "deepseek/deepseek-v4.1-flash"


def test_env_override_beats_mode(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "gpt_image_2")
    monkeypatch.setenv("IMAGE_MODEL", "gpt-image-2")
    reset_settings()
    engine = resolve_engine("cloud")
    assert engine.image.profile == "gpt_image_2"
    assert engine.image.model == "gpt-image-2"
    assert engine.image.source == "env"


def test_model_only_env_override_still_applies(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "example/model")
    reset_settings()
    engine = resolve_engine("cloud")
    assert engine.llm.profile == "openrouter"
    assert engine.llm.model == "example/model"
    assert engine.llm.model_source == "env"


def test_project_pin_beats_env_and_does_not_inherit_its_model(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "gpt_image_2")
    monkeypatch.setenv("IMAGE_MODEL", "gpt-image-2")
    reset_settings()
    engine = resolve_engine(
        "cloud",
        {"image_provider": "reapi", "image_model": ""},
    )
    assert engine.image.profile == "reapi"
    assert engine.image.model == "gpt-image-2.5-flare"
    assert engine.image.source == "project"
    assert engine.image.model_source == "project"


def test_project_model_pin_wins(monkeypatch):
    reset_settings()
    engine = resolve_engine(
        "cloud",
        {"video_provider": "reapi", "video_model": "wan3.0-video"},
    )
    assert engine.video.profile == "reapi"
    assert engine.video.model == "wan3.0-video"
    assert engine.video.model_source == "project"


def test_seedance_model_env_is_the_provider_default(monkeypatch):
    monkeypatch.setenv("VIDEO_PROVIDER", "seedance_2.5")
    monkeypatch.setenv("SEEDANCE_MODEL", "custom/seedance-2.5")
    reset_settings()
    engine = resolve_engine("cloud")
    assert engine.video.profile == "seedance_2.5"
    assert engine.video.model == "custom/seedance-2.5"


def test_tts_enabled_false_is_a_kill_switch(monkeypatch):
    monkeypatch.setenv("TTS_ENABLED", "false")
    reset_settings()
    engine = resolve_engine("cloud", {"tts_profile": "reapi"})
    assert engine.tts.profile == "none"
    assert engine.tts.model == ""


def test_unknown_project_profile_falls_back(monkeypatch):
    reset_settings()
    engine = resolve_engine("cloud", {"image_provider": "not-a-provider"})
    assert engine.image.profile == "reapi"
    assert engine.image.source == "mode"
