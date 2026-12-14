"""reAPI request bodies and the async task client. No live API calls."""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import reset_settings
from app.services.image.client import ImageClient, reapi_image_body
from app.services.reapi.client import ReapiClient, ReapiError, ReapiResult
from app.services.reapi.params import http_urls, reference_data_url, reapi_slot, resolve_tts_voice
from app.services.tts.client import TtsClient, reapi_tts_body
from app.services.video.client import VideoClient, reapi_video_body


class TestReapiSlot:
    def test_known_wire_ids_land_in_the_studio_slot(self):
        assert reapi_slot("gpt-image-2.5-flare") == "image"
        assert reapi_slot("nano-banana-2.1") == "image"
        assert reapi_slot("flux-2") == "image"
        assert reapi_slot("kling-image-4-0") == "image"
        assert reapi_slot("minimax-h3-image") == "image"
        assert reapi_slot("doubao-seedance-2.0-fast-face") == "video"
        assert reapi_slot("wan3.0-video") == "video"
        assert reapi_slot("gemini-omni") == "video"
        assert reapi_slot("flux-3-video") == "video"
        assert reapi_slot("minimax-h3") == "video"
        assert reapi_slot("speech-2.8-turbo") == "tts"
        assert reapi_slot("ai-essay-writer") == ""


class TestReferenceDataUrl:
    def test_http_urls_keep_data_urls(self):
        kept, ignored = http_urls(["data:image/jpeg;base64,YQ==", "projects/p/a.png", "https://cdn.example/a.png"])
        assert kept == ["data:image/jpeg;base64,YQ==", "https://cdn.example/a.png"]
        assert ignored == ["projects/p/a.png"]

    def test_stored_picture_is_published_as_https(self, monkeypatch):
        class _Store:
            def get(self, key):
                if key != "projects/p/still/a.jpg":
                    raise FileNotFoundError(key)
                return b"\xff\xd8\xff"

        monkeypatch.setattr("app.services.storage.store.get_store", lambda: _Store())
        monkeypatch.setattr(
            "app.services.reapi.params.host_reference",
            lambda data, filename, content_type="image/jpeg": "https://files.catbox.moe/ref.jpg",
        )
        from app.workflow.jobs import _reapi_public_refs

        sent, note = _reapi_public_refs(["projects/p/still/a.jpg", "projects/missing.png"])
        assert sent == ["https://files.catbox.moe/ref.jpg"]
        assert "not be read" in note

    def test_data_url_is_sent_on_gpt_image(self):
        data_url = reference_data_url(b"\xff\xd8\xff", "image/jpeg")
        body, ignored = reapi_image_body(
            model="gpt-image-2.5-flare",
            prompt="a fox",
            size="1024x1024",
            image_urls=[data_url],
        )
        assert body["image_urls"] == [data_url]
        assert data_url.startswith("data:image/jpeg;base64,")
        assert ignored == []
        video, ignored_video, _notes = reapi_video_body(
            model="doubao-seedance-2.0-fast-face",
            prompt="a fox",
            duration=5,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=False,
            image_urls=[data_url],
        )
        assert video["image_urls"] == [data_url]
        assert ignored_video == []


class TestImageBodies:
    def test_gpt_image_uses_size_and_quality(self):
        body, ignored = reapi_image_body(
            model="gpt-image-2.5-flare",
            prompt="a fox",
            size="1536x1024",
            image_url="https://cdn.example/ref.png",
            quality="low",
        )
        assert body == {
            "model": "gpt-image-2.5-flare",
            "prompt": "a fox",
            "size": "1536x1024",
            "quality": "low",
            "image_urls": ["https://cdn.example/ref.png"],
        }
        assert ignored == []

    def test_nano_banana_uses_ratio_and_resolution(self):
        body, ignored = reapi_image_body(
            model="nano-banana-2.1",
            prompt="a fox",
            size="1280x720",
            resolution="2k",
            image_url="projects/p/still/a.png",
        )
        assert body["aspect_ratio"] == "16:9"
        assert body["resolution"] == "2k"
        assert "image_urls" not in body
        assert ignored == ["projects/p/still/a.png"]

    def test_flux_uses_input_urls(self):
        body, _ignored = reapi_image_body(
            model="flux-2",
            prompt="a fox",
            size="1024x1024",
            resolution="4k",
            image_url="https://cdn.example/ref.png",
        )
        assert body["aspect_ratio"] == "1:1"
        assert body["resolution"] == "1K"
        assert body["input_urls"] == ["https://cdn.example/ref.png"]

    def test_seedream_single_image_is_a_string(self):
        body, _ignored = reapi_image_body(
            model="doubao-seedream-5-5",
            prompt="a fox",
            size="2560x1440",
            image_url="https://cdn.example/ref.png",
        )
        assert body["image"] == "https://cdn.example/ref.png"
        assert body["size"] == "2560x1440"


class TestVideoBodies:
    def test_seedance_clamps_duration_and_keeps_audio_flag(self):
        body, ignored, notes = reapi_video_body(
            model="doubao-seedance-2.0-fast-face",
            prompt="walks",
            duration=2,
            resolution="1280x720",
            aspect_ratio="16:9",
            generate_audio=False,
            image_urls=["https://cdn.example/still.png", "projects/p/still/a.png"],
        )
        assert body["resolution"] == "720p"
        assert body["duration"] == 4
        assert body["size"] == "16:9"
        assert body["generate_audio"] is False
        assert body["image_urls"] == ["https://cdn.example/still.png"]
        assert ignored == ["projects/p/still/a.png"]
        assert notes["duration_sent"] == 4

    def test_wan_uppercases_resolution_and_filters(self):
        body, _ignored, notes = reapi_video_body(
            model="wan3.0-video",
            prompt="walks",
            duration=2,
            resolution="480p",
            aspect_ratio="16:9",
            generate_audio=True,
            resolution_override="720p",
        )
        assert body["resolution"] == "720P"
        assert body["duration"] == 2
        assert body["audio"] is True
        assert body["content_filter"] is True
        assert notes == {}

    def test_omni_uses_aspect_ratio(self):
        body, _ignored, _notes = reapi_video_body(
            model="gemini-omni",
            prompt="walks",
            duration=4,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert body["aspect_ratio"] == "16:9"
        assert "size" not in body
        assert body["duration"] == 4


class TestTtsBodies:
    def test_voice_map_beats_a_character_name(self):
        assert (
            resolve_tts_voice(
                "narrator",
                default="English_Trustworthy_Man",
                mapping={"narrator": "English_Graceful_Lady"},
            )
            == "English_Graceful_Lady"
        )

    def test_preset_voice_id_passes_through(self):
        assert (
            resolve_tts_voice("English_Aussie_Bloke", default="English_Trustworthy_Man", mapping={})
            == "English_Aussie_Bloke"
        )

    def test_wav_omits_bitrate_and_unknown_emotion(self):
        body = reapi_tts_body(
            model="speech-2.8-turbo",
            text="Hello",
            voice="swordsman",
            response_format="wav",
            instructions="measured",
        )
        assert body["voice_setting"]["voice_id"] == "English_Trustworthy_Man"
        assert "emotion" not in body["voice_setting"]
        assert body["audio_setting"] == {"format": "wav", "sample_rate": 32000, "channel": 1}

    def test_mp3_emotion_is_forwarded(self):
        body = reapi_tts_body(
            model="speech-2.8-turbo",
            text="Hello",
            voice="narrator",
            response_format="mp3",
            instructions="calm",
            voice_map={"narrator": "English_Trustworthy_Man"},
        )
        assert body["voice_setting"]["emotion"] == "calm"
        assert body["audio_setting"]["bitrate"] == 128000


def _script(polls: dict, *, fail: bool = False, rate_limit: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/generations"):
            polls["submit"] = json.loads(request.content.decode())
            polls["submit_path"] = path
            return httpx.Response(200, json={"id": "task_1", "status": "processing", "model": polls["submit"]["model"]})
        if "/tasks/" in path:
            polls["polls"] = polls.get("polls", 0) + 1
            if rate_limit and polls["polls"] == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "1"},
                    json={"error": {"code": 50001, "message": "rate limited"}},
                )
            if fail:
                return httpx.Response(
                    200,
                    json={
                        "id": "task_1",
                        "status": "failed",
                        "usage": {"credits": 0},
                        "error": {
                            "code": 80006,
                            "message": "Request violates content policy",
                            "request_id": "req_1",
                        },
                    },
                )
            kind = "image_urls"
            url = "https://cdn.example/0.png"
            if path.endswith("/videos/generations") or polls.get("submit_path", "").endswith("/videos/generations"):
                kind = "video_urls"
                url = "https://cdn.example/0.mp4"
            if polls.get("submit_path", "").endswith("/audio/generations"):
                kind = "audio_urls"
                url = "https://cdn.example/0.wav"
            return httpx.Response(
                200,
                json={
                    "id": "task_1",
                    "status": "completed",
                    "model": (polls.get("submit") or {}).get("model"),
                    "output": {kind: [url]},
                    "usage": {"credits": 10},
                },
            )
        if request.url.host == "cdn.example":
            return httpx.Response(200, content=b"media-bytes", headers={"content-type": "image/png"})
        return httpx.Response(404, json={"error": {"message": "missing"}})

    return handler


class TestReapiClient:
    def test_submit_poll_and_download(self, monkeypatch):
        monkeypatch.setattr("app.services.reapi.client.time.sleep", lambda *_: None)
        seen = {}
        client = ReapiClient(
            "https://api.reapi.ai/v1",
            "sk-test",
            transport=httpx.MockTransport(_script(seen)),
            poll_interval=0,
        )
        result = client.run("images/generations", {"model": "gpt-image-2.5-flare", "prompt": "a fox"}, kind="image", timeout=5)
        assert result.task_id == "task_1"
        assert result.data == b"media-bytes"
        assert result.credits == 10
        assert result.extension == "png"
        assert seen["submit"]["prompt"] == "a fox"
        assert seen["polls"] == 1

    def test_failed_task_raises_with_code(self, monkeypatch):
        monkeypatch.setattr("app.services.reapi.client.time.sleep", lambda *_: None)
        client = ReapiClient(
            "https://api.reapi.ai/v1",
            "sk-test",
            transport=httpx.MockTransport(_script({}, fail=True)),
        )
        with pytest.raises(ReapiError, match="content policy") as exc:
            client.run("images/generations", {"model": "gpt-image-2.5-flare", "prompt": "x"}, kind="image", timeout=5)
        assert exc.value.code == "80006"
        assert exc.value.request_id == "req_1"

    def test_rate_limit_then_completes(self, monkeypatch):
        monkeypatch.setattr("app.services.reapi.client.time.sleep", lambda *_: None)
        seen = {}
        client = ReapiClient(
            "https://api.reapi.ai/v1",
            "sk-test",
            transport=httpx.MockTransport(_script(seen, rate_limit=True)),
        )
        result = client.run("videos/generations", {"model": "wan3.0-video", "prompt": "x"}, kind="video", timeout=5)
        assert result.urls[0].endswith(".mp4")
        assert seen["polls"] == 2

    def test_submit_error_is_not_retried(self):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(
                400,
                json={"error": {"code": 20003, "message": "group unavailable", "request_id": "req_x"}},
            )

        client = ReapiClient("https://api.reapi.ai/v1", "sk-test", transport=httpx.MockTransport(handler))
        with pytest.raises(ReapiError, match="group unavailable") as exc:
            client.run("images/generations", {"model": "x", "prompt": "x"}, kind="image", timeout=5)
        assert exc.value.status == 400
        assert calls["n"] == 1


class TestClients:
    def test_image_client_stores_bytes_and_skips_local_ref(self, monkeypatch):
        monkeypatch.setenv("REAPI_API_KEY", "sk-test")
        monkeypatch.setenv("REAPI_IMAGE_QUALITY", "low")
        reset_settings()
        calls = {}

        def fake_run(self, path, body, *, kind, timeout, poll_interval=None):
            calls["path"] = path
            calls["body"] = body
            return ReapiResult(
                task_id="task_img",
                kind=kind,
                model=body["model"],
                urls=["https://cdn.example/0.png"],
                data=b"png",
                credits=10,
                content_type="image/png",
                extension="png",
            )

        monkeypatch.setattr("app.services.image.client.ReapiClient.run", fake_run)
        result = ImageClient("reapi").generate(
            "a fox",
            size="1024x1024",
            image_url="projects/p/still/a.png",
            project_id="p1",
        )
        assert calls["path"] == "images/generations"
        assert calls["body"]["model"] == "gpt-image-2.5-flare"
        assert calls["body"]["quality"] == "low"
        assert "image_urls" not in calls["body"]
        assert result.provider == "reapi"
        assert result.image_path.startswith("projects/p1/still/")
        assert result.extra["credits"] == 10
        assert result.extra["ignored_image_url"] == "projects/p/still/a.png"

    def test_video_client_stores_a_storage_key(self, monkeypatch):
        monkeypatch.setenv("REAPI_API_KEY", "sk-test")
        reset_settings()
        calls = {}

        def fake_run(self, path, body, *, kind, timeout, poll_interval=None):
            calls["body"] = body
            return ReapiResult(
                task_id="task_vid",
                kind=kind,
                model=body["model"],
                urls=["https://cdn.example/0.mp4"],
                data=b"mp4",
                credits=124,
                content_type="video/mp4",
                extension="mp4",
            )

        monkeypatch.setattr("app.services.video.client.ReapiClient.run", fake_run)
        result = VideoClient("reapi").generate(
            "a walk",
            duration=4,
            resolution="720p",
            image_urls=["https://cdn.example/still.png"],
            project_id="p1",
        )
        assert calls["body"]["model"] == "doubao-seedance-2.0-fast-face"
        assert calls["body"]["image_urls"] == ["https://cdn.example/still.png"]
        assert result.provider == "reapi"
        assert result.clip_path.startswith("projects/p1/panel_clip/")
        assert result.clip_path.endswith(".mp4")
        assert result.extra["credits"] == 124

    def test_tts_client_maps_voice(self, monkeypatch):
        monkeypatch.setenv("REAPI_API_KEY", "sk-test")
        monkeypatch.setenv("REAPI_TTS_VOICE_MAP", '{"swordsman":"English_Trustworthy_Man"}')
        reset_settings()
        calls = {}

        def fake_run(self, path, body, *, kind, timeout, poll_interval=None):
            calls["path"] = path
            calls["body"] = body
            return ReapiResult(
                task_id="task_vo",
                kind=kind,
                model=body["model"],
                urls=["https://cdn.example/0.wav"],
                data=b"RIFF",
                credits=1,
                content_type="audio/wav",
                extension="wav",
            )

        monkeypatch.setattr("app.services.tts.client.ReapiClient.run", fake_run)
        result = TtsClient("reapi").synthesize("Hello from reAPI.", voice="swordsman", project_id="p1")
        assert calls["path"] == "audio/generations"
        assert calls["body"]["model"] == "speech-2.8-turbo"
        assert calls["body"]["voice_setting"]["voice_id"] == "English_Trustworthy_Man"
        assert result.provider == "reapi"
        assert result.audio_path.startswith("projects/p1/vo/")
        assert result.extra["credits"] == 1
