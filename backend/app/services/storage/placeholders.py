from __future__ import annotations

from io import BytesIO
import wave

from PIL import Image


def tiny_png(size: tuple[int, int] = (64, 36), color: tuple[int, int, int] = (18, 16, 14)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def silent_wav(seconds: float = 0.4, rate: int = 22050) -> bytes:
    frames = int(max(seconds, 0.2) * rate)
    buf = BytesIO()
    with wave.open(buf, "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()
