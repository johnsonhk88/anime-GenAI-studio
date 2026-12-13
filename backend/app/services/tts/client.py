from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.core.config import Settings, get_settings, profile_api_key, profile_base_url, profile_model
from app.core.profiles import TTS_PROFILES, require_profile
from app.services.artifacts import put_bytes, safe_name
from app.services.http import join_url, request
from app.services.mode_factory import resolve_slots
from app.services.reapi.client import ReapiClient
from app.services.reapi.params import TTS_EMOTIONS, parse_voice_map, resolve_tts_voice


@dataclass
class AudioResult:
    audio_path: str
    provider: str
    model: str
    text: str
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "audio_path": self.audio_path,
            "provider": self.provider,
            "model": self.model,
            "text": self.text,
            **self.extra,
        }


def reapi_tts_body(
    *,
    model: str,
    text: str,
    voice: str,
    response_format: str = "wav",
    instructions: Optional[str] = None,
    default_voice: str = "English_Trustworthy_Man",
    voice_map: Optional[dict[str, str]] = None,
    speed: float = 1,
) -> dict:
    voice_id = resolve_tts_voice(voice, default=default_voice, mapping=voice_map)
    fmt = (response_format or "mp3").strip().lower()
    if fmt not in {"mp3", "wav", "flac", "pcm", "opus"}:
        fmt = "mp3"
    audio_setting: dict = {"format": fmt, "sample_rate": 32000, "channel": 1}
    if fmt == "mp3":
        audio_setting["bitrate"] = 128000
    voice_setting: dict = {"voice_id": voice_id, "speed": speed, "vol": 1, "pitch": 0}
    emotion = (instructions or "").strip().lower()
    if emotion in TTS_EMOTIONS:
        voice_setting["emotion"] = emotion
    return {
        "model": model,
        "text": text,
        "voice_setting": voice_setting,
        "audio_setting": audio_setting,
    }


def _reapi_tts(
    *,
    text: str,
    model: str,
    api_key: Optional[str],
    voice: str,
    response_format: str,
    instructions: Optional[str],
    project_id: str,
    settings: Settings,
    ref_audio: Optional[str] = None,
    ref_text: Optional[str] = None,
    speed: float = 1,
) -> AudioResult:
    if not api_key:
        raise RuntimeError("REAPI_API_KEY or REAPI_KEY is required for reapi")
    body = reapi_tts_body(
        model=model,
        text=text,
        voice=voice,
        response_format=response_format,
        instructions=instructions,
        default_voice=settings.reapi_tts_voice,
        voice_map=parse_voice_map(settings.reapi_tts_voice_map),
        speed=speed,
    )
    result = ReapiClient(
        profile_base_url("tts", "reapi", settings),
        api_key,
        poll_interval=settings.reapi_poll_interval,
    ).run(
        "audio/generations",
        body,
        kind="audio",
        timeout=settings.reapi_audio_timeout,
    )
    stored = put_bytes(
        result.data,
        project_id=project_id,
        kind="vo",
        filename=f"{safe_name(voice)}_{safe_name(text, 24)}.{result.extension}",
        content_type=result.content_type or f"audio/{result.extension}",
    )
    extra = {
        "voice": body["voice_setting"]["voice_id"],
        "audio_url": stored.url,
        "task_id": result.task_id,
        "credits": result.credits,
        "source_url": result.urls[0],
    }
    if ref_audio or ref_text:
        extra["ignored_ref_audio"] = bool(ref_audio)
        extra["note"] = "reAPI speech-2.8 does not clone from ref_audio; set REAPI_TTS_VOICE_MAP"
    return AudioResult(stored.key, "reapi", model, text, extra=extra)


class TtsClient:
    def __init__(self, provider: str, mode: str = "hybrid", model: Optional[str] = None):
        self.provider = provider
        self.mode = mode
        self.model = model
        self.settings = get_settings()

    def synthesize(
        self,
        text: str,
        *,
        voice: str = "narrator",
        response_format: str = "wav",
        ref_audio: Optional[str] = None,
        ref_text: Optional[str] = None,
        instructions: Optional[str] = None,
        project_id: str = "shared",
        speed: float = 1,
    ) -> AudioResult:
        if self.provider in ("none", "", None):
            raise RuntimeError("TTS is disabled (tts profile 'none').")
        require_profile(TTS_PROFILES, self.provider, "tts")
        model = self.model or profile_model("tts", self.provider, self.settings)
        base_url = profile_base_url("tts", self.provider, self.settings)
        api_key = profile_api_key("tts", self.provider, self.settings)
        if self.provider == "comfy_tts":
            raise RuntimeError("comfy_tts requires a Comfy workflow; use qwen3_tts on vLLM-Omni.")
        if self.provider == "reapi":
            return _reapi_tts(
                text=text,
                model=model,
                api_key=api_key,
                voice=voice,
                response_format=response_format,
                instructions=instructions,
                speed=speed,
                project_id=project_id,
                settings=self.settings,
                ref_audio=ref_audio,
                ref_text=ref_text,
            )

        body = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": response_format,
        }
        if instructions:
            body["instructions"] = instructions
        if ref_audio:
            body["ref_audio"] = ref_audio
        if ref_text:
            body["ref_text"] = ref_text

        response = request(
            "POST",
            join_url(base_url, "audio/speech"),
            api_key=api_key,
            json=body,
            timeout=180.0,
        )
        stored = put_bytes(
            response.content,
            project_id=project_id,
            kind="vo",
            filename=f"{safe_name(voice)}_{safe_name(text, 24)}.{response_format}",
            content_type="audio/wav" if response_format == "wav" else f"audio/{response_format}",
        )
        return AudioResult(stored.key, self.provider, model, text, extra={"voice": voice, "audio_url": stored.url})


def get_tts_client(
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> TtsClient:
    return TtsClient(provider or resolve_slots(mode).tts, mode=mode, model=model)


def synthesize_speech(
    text: str,
    mode: str = "hybrid",
    provider: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs,
) -> AudioResult:
    return get_tts_client(mode, provider=provider, model=model).synthesize(text, **kwargs)
