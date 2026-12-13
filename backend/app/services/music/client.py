from __future__ import annotations

from dataclasses import dataclass, field

from app.core.config import get_settings, profile_api_key, profile_base_url
from app.services.artifacts import put_bytes, safe_name
from app.services.mode_factory import is_mock
from app.services.storage.placeholders import silent_wav

SUNO_VERSIONS = {"V6", "V6_MINI", "V6_WILD"}


@dataclass
class MusicResult:
    audio_path: str
    provider: str
    prompt: str
    duration: float
    model: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "audio_path": self.audio_path,
            "provider": self.provider,
            "model": self.model,
            "prompt": self.prompt,
            "duration": self.duration,
            **self.extra,
        }


def _has_spoken_quote(text: str) -> bool:
    return any(mark in text for mark in ('"', "“", "「", "『"))


def music_body(
    *,
    model: str,
    prompt: str,
    title: str,
    duration: float,
    instrumental: bool = True,
    version: str = "V6",
) -> dict:
    """Shape one reAPI audio generation. Each family has its own required fields."""
    wire = (model or "suno-music").strip() or "suno-music"
    style = (prompt or "").strip()
    if not style:
        raise ValueError("Write a music prompt first.")
    if wire.startswith("mureka"):
        lyrics = style[:3000]
        if instrumental:
            lyrics = f"[Instrumental]\n{style}"[:3000]
        return {
            "model": "mureka-v9-song",
            "lyrics": lyrics,
            "prompt": style[:1024],
            "number_of_songs": 1,
            "output_format": "mp3",
        }
    if wire.startswith("seed-audio"):
        spoken = style
        if not _has_spoken_quote(spoken):
            spoken = f'[00:00] {style}\n[00:02] Narrator: "Scene."'
        return {
            "model": "seed-audio-1-5-text-to-audio",
            "prompt": spoken[:10000],
            "output_format": "mp3",
        }
    return suno_body(
        model=wire,
        prompt=style,
        title=title,
        duration=duration,
        instrumental=instrumental,
        version=version,
    )


def suno_body(
    *,
    model: str,
    prompt: str,
    title: str,
    duration: float,
    instrumental: bool = True,
    version: str = "V6",
) -> dict:
    """Build a reAPI Suno score request. Instrumental custom mode honours duration."""
    style = (prompt or "").strip()
    if not style:
        raise ValueError("Write a music prompt first.")
    wire = (model or "suno-music").strip() or "suno-music"
    suno_version = version if version in SUNO_VERSIONS else "V6"
    seconds = int(duration or 30)
    seconds = min(360, max(10, seconds))
    if wire == "suno-sounds":
        return {
            "model": "suno-sounds",
            "prompt": style[:500],
            "version": suno_version,
            "sound_loop": True,
        }
    return {
        "model": "suno-music" if not wire.startswith("suno-") else wire,
        "custom_mode": True,
        "instrumental": bool(instrumental),
        "version": suno_version,
        "title": ((title or "Score").strip() or "Score")[:80],
        "style": style[:1000],
        "duration": seconds,
    }


def _silence(prompt: str, duration: float, project_id: str, provider: str) -> MusicResult:
    stored = put_bytes(
        silent_wav(min(duration, 30.0)),
        project_id=project_id,
        kind="bgm",
        filename=f"{safe_name(prompt or 'score')}.wav",
        content_type="audio/wav",
    )
    return MusicResult(stored.key, provider, prompt, duration, extra={"audio_url": stored.url})


def _reapi_music(
    *,
    prompt: str,
    title: str,
    duration: float,
    model: str,
    instrumental: bool,
    version: str,
    project_id: str,
) -> MusicResult:
    from app.services.reapi.client import ReapiClient

    settings = get_settings()
    api_key = profile_api_key("music", "reapi", settings)
    if not api_key:
        raise RuntimeError("REAPI_API_KEY or REAPI_KEY is required for music")
    body = music_body(
        model=model,
        prompt=prompt,
        title=title,
        duration=duration,
        instrumental=instrumental,
        version=version,
    )
    client = ReapiClient(
        profile_base_url("music", "reapi", settings),
        api_key,
        poll_interval=settings.reapi_poll_interval,
    )
    result = client.run(
        "audio/generations",
        body,
        kind="audio",
        timeout=settings.reapi_audio_timeout,
    )
    tracks = []
    first_key = ""
    for index, url in enumerate(result.urls):
        if index == 0:
            data, content_type = result.data, result.content_type
        else:
            data, content_type = client.download(url)
        stored = put_bytes(
            data,
            project_id=project_id,
            kind="bgm",
            filename=f"{safe_name(title or 'score')}_{index + 1}.{result.extension or 'mp3'}",
            content_type=content_type or f"audio/{result.extension or 'mp3'}",
        )
        if index == 0:
            first_key = stored.key
        tracks.append(
            {
                "audio_path": stored.key,
                "audio_url": stored.url,
                "source_url": url,
            }
        )
    return MusicResult(
        first_key,
        "reapi",
        prompt,
        float(body.get("duration") or duration),
        model=body["model"],
        extra={
            "task_id": result.task_id,
            "credits": result.credits,
            "audio_url": tracks[0]["audio_url"] if tracks else "",
            "tracks": tracks,
            "instrumental": body.get("instrumental", True),
            "version": body.get("version") or "",
        },
    )


def generate_bgm(
    prompt: str,
    duration: float = 30.0,
    project_id: str = "shared",
    *,
    profile: str = "",
    model: str = "",
    title: str = "Score",
    instrumental: bool = True,
    version: str = "V6",
) -> MusicResult:
    """Generate a score bed. Mock stays silent. A live call uses the music engine."""
    if is_mock():
        return _silence(prompt, duration, project_id, "mock_silence")
    chosen = (profile or "").strip() or "none"
    if chosen == "none":
        raise RuntimeError("No music engine is connected. Choose reapi and suno-music.")
    if chosen != "reapi":
        raise RuntimeError(f"music profile '{chosen}' is not implemented")
    return _reapi_music(
        prompt=prompt,
        title=title,
        duration=duration,
        model=model or "suno-music",
        instrumental=instrumental,
        version=version,
        project_id=project_id,
    )
