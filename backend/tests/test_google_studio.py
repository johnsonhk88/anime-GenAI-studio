"""Google AI Studio image/video helpers. No live API calls."""

from __future__ import annotations

import base64
import sys
from types import ModuleType, SimpleNamespace

import pytest

from app.core.config import reset_settings
from app.services.google.client import (
    aspect_ratio_from_size,
    generate_studio_image,
    generate_studio_video,
    image_bytes_from_response,
    poll_interaction,
    video_bytes_from_interaction,
    video_duration_label,
    video_resolution_label,
)
from app.services.image.client import ImageClient
from app.services.storage.placeholders import tiny_png
from app.services.video.client import VideoClient


class TestSizeMapping:
    def test_square_and_named_ratio(self):
        assert aspect_ratio_from_size("1024x1024") == "1:1"
        assert aspect_ratio_from_size("16:9") == "16:9"
        assert aspect_ratio_from_size("") == "1:1"

    def test_landscape_pixels_map_to_nearest_ratio(self):
        assert aspect_ratio_from_size("1280x720") == "16:9"

    def test_duration_and_resolution_labels(self):
        assert video_duration_label(4.5) == "5s"
        assert video_duration_label(0.2) == "1s"
        assert video_resolution_label("720p") == "720p"
        assert video_resolution_label("1920x1080") == "1080p"
        assert video_resolution_label("") == "720p"


class TestMediaDecode:
    def test_inline_bytes(self):
        response = SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"png"))])
        assert image_bytes_from_response(response) == b"png"

    def test_inline_base64_string(self):
        encoded = base64.b64encode(b"png").decode()
        response = SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=encoded))])
        assert image_bytes_from_response(response) == b"png"

    def test_video_block_from_output_and_steps(self):
        direct = SimpleNamespace(output_video=SimpleNamespace(data=b"mp4"), steps=None)
        assert video_bytes_from_interaction(direct) == b"mp4"
        stepped = SimpleNamespace(
            output_video=None,
            steps=[
                SimpleNamespace(
                    type="model_output",
                    content=[SimpleNamespace(type="video", data=base64.b64encode(b"clip").decode())],
                )
            ],
        )
        assert video_bytes_from_interaction(stepped) == b"clip"


class TestPoll:
    def test_sync_create_is_not_polled(self):
        client = SimpleNamespace(interactions=SimpleNamespace(get=lambda **_: pytest.fail("get called")))
        done = SimpleNamespace(status=None, id="nope")
        assert poll_interaction(client, done) is done

    def test_in_progress_polls_until_completed(self, monkeypatch):
        monkeypatch.setattr("app.services.google.client.time.sleep", lambda _: None)
        calls = {"n": 0}

        def get(*, id, api_version):
            assert id == "job1"
            assert api_version == "v1beta"
            calls["n"] += 1
            return SimpleNamespace(id=id, status="completed")

        client = SimpleNamespace(interactions=SimpleNamespace(get=get))
        pending = SimpleNamespace(id="job1", status="in_progress")
        finished = poll_interaction(client, pending, timeout=5, interval=0)
        assert finished.status == "completed"
        assert calls["n"] == 1

    def test_failed_status_raises(self):
        failed = SimpleNamespace(status="failed", errors="quota", id="job")
        with pytest.raises(RuntimeError, match="quota"):
            poll_interaction(SimpleNamespace(), failed)


class TestSdkContract:
    def test_image_call_matches_notebook(self, monkeypatch):
        calls = {}

        class FakeModels:
            def generate_content(self, *, model, contents, config):
                calls["model"] = model
                calls["contents"] = contents
                calls["config"] = config
                return SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"png"))])

        class FakeClient:
            def __init__(self, api_key):
                calls["api_key"] = api_key
                self.models = FakeModels()

        class FakeImageConfig:
            def __init__(self, aspect_ratio):
                self.aspect_ratio = aspect_ratio

        class FakeGenerateContentConfig:
            def __init__(self, response_modalities, image_config):
                self.response_modalities = response_modalities
                self.image_config = image_config

        fake_genai = ModuleType("google.genai")
        fake_genai.Client = FakeClient
        fake_types = ModuleType("google.genai.types")
        fake_types.ImageConfig = FakeImageConfig
        fake_types.GenerateContentConfig = FakeGenerateContentConfig
        fake_google = ModuleType("google")
        fake_google.genai = fake_genai
        monkeypatch.setitem(sys.modules, "google", fake_google)
        monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
        monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

        raw = generate_studio_image("k", "gemini-3.1-flash-lite-image", "a fox", "1024x1024")
        assert raw == b"png"
        assert calls["api_key"] == "k"
        assert calls["model"] == "gemini-3.1-flash-lite-image"
        assert calls["contents"] == "a fox"
        assert calls["config"].response_modalities == ["IMAGE"]
        assert calls["config"].image_config.aspect_ratio == "1:1"

    def test_video_call_matches_notebook(self, monkeypatch):
        monkeypatch.setattr("app.services.google.client.time.sleep", lambda _: None)
        calls = {}

        class FakeInteractions:
            def create(self, **kwargs):
                calls["create"] = kwargs
                return SimpleNamespace(id="job1", status="in_progress")

            def get(self, *, id, api_version):
                calls["get"] = {"id": id, "api_version": api_version}
                return SimpleNamespace(
                    id=id,
                    status="completed",
                    output_video=SimpleNamespace(data=base64.b64encode(b"mp4").decode()),
                    steps=None,
                )

        class FakeClient:
            def __init__(self, api_key):
                calls["api_key"] = api_key
                self.interactions = FakeInteractions()

        fake_genai = ModuleType("google.genai")
        fake_genai.Client = FakeClient
        fake_google = ModuleType("google")
        fake_google.genai = fake_genai
        monkeypatch.setitem(sys.modules, "google", fake_google)
        monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

        raw = generate_studio_video(
            "k",
            "gemini-omni-flash-preview",
            "a glider",
            duration=8,
            resolution="1280x720",
            aspect_ratio="16:9",
            timeout=5,
        )
        assert raw == b"mp4"
        assert calls["create"]["api_version"] == "v1beta"
        assert calls["create"]["response_format"] == {
            "type": "video",
            "duration": "8s",
            "aspect_ratio": "16:9",
            "resolution": "720p",
        }
        assert calls["get"]["api_version"] == "v1beta"


class TestClients:
    def test_cloud_image_uses_studio_helper(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
        reset_settings()
        captured = {}

        def fake(api_key, model, prompt, size):
            captured.update(api_key=api_key, model=model, prompt=prompt, size=size)
            return tiny_png()

        monkeypatch.setattr("app.services.google.client.generate_studio_image", fake)
        result = ImageClient("nano_banana_2").generate("a fox", size="1280x720", project_id="p1")
        assert captured == {
            "api_key": "gemini-test",
            "model": "gemini-3.1-flash-lite-image",
            "prompt": "a fox",
            "size": "1280x720",
        }
        assert result.provider == "nano_banana_2"
        assert result.image_path

    def test_reference_image_is_not_sent(self, monkeypatch):
        monkeypatch.setenv("GOOGLE_API_KEY", "google-test")
        reset_settings()
        monkeypatch.setattr("app.services.google.client.generate_studio_image", lambda *a, **k: tiny_png())
        result = ImageClient("nano_banana_2").generate("a fox", image_url="https://example.test/ref.png")
        assert result.extra["ignored_image_url"] == "https://example.test/ref.png"

    def test_cloud_video_uses_studio_helper(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
        reset_settings()
        captured = {}

        def fake(api_key, model, prompt, *, duration, resolution, aspect_ratio, timeout=600.0):
            captured.update(
                api_key=api_key,
                model=model,
                prompt=prompt,
                duration=duration,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
            )
            return b"mp4"

        monkeypatch.setattr("app.services.google.client.generate_studio_video", fake)
        result = VideoClient("gemini_omni").generate(
            "a glider",
            duration=8,
            resolution="720p",
            image_urls=["https://example.test/still.png"],
        )
        assert captured["model"] == "gemini-omni-flash-preview"
        assert captured["api_key"] == "gemini-test"
        assert result.provider == "gemini_omni"
        assert result.clip_path.endswith("_gemini_omni.mp4")
        assert result.extra["ignored_image_urls"] == ["https://example.test/still.png"]
        assert result.extra["backend"] == "google_ai_studio"

    def test_veo_points_at_gemini_omni(self):
        with pytest.raises(RuntimeError, match="gemini_omni"):
            VideoClient("veo").generate("a glider")
