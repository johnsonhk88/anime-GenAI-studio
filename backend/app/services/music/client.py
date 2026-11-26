from __future__ import annotations

from dataclasses import dataclass

from app.services.artifacts import put_bytes, safe_name
from app.services.mode_factory import is_mock
from app.services.storage.placeholders import silent_wav


@dataclass
class MusicResult:
    audio_path: str
    provider: str
    prompt: str
    duration: float

    def to_dict(self) -> dict:
        return {
            "audio_path": self.audio_path,
            "provider": self.provider,
            "prompt": self.prompt,
            "duration": self.duration,
        }


def generate_bgm(prompt: str, duration: float = 30.0, project_id: str = "shared") -> MusicResult:
    """Generate a score bed. First slice: silent WAV placeholder (mock or no music engine)."""
    stored = put_bytes(
        silent_wav(min(duration, 30.0)),
        project_id=project_id,
        kind="bgm",
        filename=f"{safe_name(prompt or 'score')}.wav",
        content_type="audio/wav",
    )
    provider = "mock_silence" if is_mock() else "placeholder_silence"
    return MusicResult(stored.key, provider, prompt, duration)
