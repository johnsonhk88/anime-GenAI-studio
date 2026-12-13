"""Music engine request body. No live provider calls."""

from app.services.music.client import music_body, suno_body


def test_suno_music_is_an_instrumental_score():
    body = suno_body(
        model="suno-music",
        prompt="rainy night, low strings",
        title="Score bed",
        duration=30,
        instrumental=True,
        version="V6",
    )
    assert body["model"] == "suno-music"
    assert body["custom_mode"] is True
    assert body["instrumental"] is True
    assert body["duration"] == 30
    assert body["style"] == "rainy night, low strings"
    assert body["version"] == "V6"


def test_suno_sounds_is_a_looping_bed():
    body = suno_body(
        model="suno-sounds",
        prompt="city rain ambience",
        title="Bed",
        duration=12,
        version="V6_MINI",
    )
    assert body == {
        "model": "suno-sounds",
        "prompt": "city rain ambience",
        "version": "V6_MINI",
        "sound_loop": True,
    }


def test_mureka_sends_lyrics_and_style():
    body = music_body(
        model="mureka-v9-song",
        prompt="soft piano, no drums",
        title="Score",
        duration=30,
        instrumental=True,
    )
    assert body["model"] == "mureka-v9-song"
    assert body["prompt"] == "soft piano, no drums"
    assert body["lyrics"].startswith("[Instrumental]")
    assert body["number_of_songs"] == 1


def test_seed_audio_adds_a_spoken_line_when_missing():
    body = music_body(
        model="seed-audio-1-5-text-to-audio",
        prompt="warm lo-fi piano",
        title="Score",
        duration=20,
    )
    assert body["model"] == "seed-audio-1-5-text-to-audio"
    assert '"' in body["prompt"]


def test_empty_prompt_is_rejected():
    try:
        suno_body(model="suno-music", prompt="  ", title="Score", duration=30)
    except ValueError as exc:
        assert "prompt" in str(exc)
    else:
        raise AssertionError("empty prompt should fail")
