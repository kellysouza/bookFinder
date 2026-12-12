import io
import json
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_voice
from app.rules.voice import MAX_SPOKEN_CHARS, acted_text, spoken_text
from app.voice import (
    CACHED_LINES,
    MODEL_IDS,
    SPEEDS,
    VOICE_IDS,
    ElevenLabsVoice,
    VoiceUnavailable,
    post_speech,
)

client = TestClient(app)


def test_a_short_reply_is_read_whole_with_spaces_collapsed():
    assert spoken_text("  Ah,  seeker!\nThat is The Fall. ") == "Ah, seeker! That is The Fall."


def test_a_long_reply_stops_at_the_last_full_sentence():
    reply = "One short sentence. " + "word " * 200
    assert spoken_text(reply) == "One short sentence."


def test_a_long_reply_with_no_sentence_end_stops_at_a_space():
    text = spoken_text("word " * 200)
    assert len(text) <= MAX_SPOKEN_CHARS
    assert text.endswith("word")


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, float]] = []

    def __call__(self, text: str, voice_id: str, model_id: str, speed: float) -> bytes:
        self.calls.append((text, voice_id, model_id, speed))
        return b"ID3audio"


def test_each_guide_speaks_with_its_own_voice():
    post = Recorder()
    voice = ElevenLabsVoice(post, key="k")
    assert voice.speak("Hello.", "wizard") == b"ID3audio"
    voice.speak("Hello, dear.", "librarian")
    assert post.calls == [
        ("Hello.", VOICE_IDS["wizard"], "eleven_flash_v2_5", SPEEDS["wizard"]),
        ("[cheerfully] Hello, dear.", VOICE_IDS["librarian"], "eleven_v3", SPEEDS["librarian"]),
    ]
    assert all(0.7 <= speed <= 1.2 for speed in SPEEDS.values())
    assert VOICE_IDS["wizard"] != VOICE_IDS["librarian"]


@pytest.mark.parametrize(("line", "cue"), [
    ('Off to the catalog for "a cozy mystery"!', "[excited]"),
    ("Can you tell me a little more, dear?", "[cheerfully]"),
    ("Here we are...", "[cheerfully]"),
])
def test_each_line_gets_one_acting_cue(line, cue):
    assert acted_text(line) == f"{cue} {line}"


def test_the_wizard_gets_no_cue_because_flash_would_say_it_aloud():
    post = Recorder()
    ElevenLabsVoice(post, key="k").speak("Hmm... the archives...", "wizard")
    assert post.calls[0][0] == "Hmm... the archives..."


def test_a_practice_run_uses_the_fast_model_with_no_cue():
    post = Recorder()
    ElevenLabsVoice(post, key="k").speak("Oh, hello, dear!", "librarian", fast=True)
    assert post.calls == [("Oh, hello, dear!", VOICE_IDS["librarian"], "eleven_flash_v2_5", SPEEDS["librarian"])]


def test_speak_route_passes_fast_through():
    post = Recorder()
    app.dependency_overrides[get_voice] = lambda: ElevenLabsVoice(post, key="k")
    try:
        response = client.post("/speak", json={"text": "Behold!", "guide": "librarian", "fast": True})
    finally:
        app.dependency_overrides.pop(get_voice, None)
    assert response.status_code == 200
    assert post.calls[0][2] == "eleven_flash_v2_5"


def test_a_repeated_line_is_served_from_the_cache():
    post = Recorder()
    voice = ElevenLabsVoice(post, key="k")
    first = voice.speak("Hello, dear.", "librarian")
    assert voice.speak("Hello, dear.", "librarian") == first
    assert len(post.calls) == 1
    voice.speak("Hello, dear.", "librarian", fast=True)
    assert len(post.calls) == 2


def test_the_cache_keeps_a_bounded_number_of_lines():
    post = Recorder()
    voice = ElevenLabsVoice(post, key="k")
    for number in range(CACHED_LINES + 1):
        voice.speak(f"Line {number}.", "wizard")
    voice.speak("Line 0.", "wizard")
    assert len(post.calls) == CACHED_LINES + 2


def test_a_failed_line_is_not_cached():
    calls: list[str] = []

    def flaky(text: str, _voice_id: str, _model_id: str, _speed: float) -> bytes:
        calls.append(text)
        if len(calls) == 1:
            raise urllib.error.URLError("down")
        return b"ID3audio"

    voice = ElevenLabsVoice(flaky, key="k")
    with pytest.raises(VoiceUnavailable):
        voice.speak("Hello.", "wizard")
    assert voice.speak("Hello.", "wizard") == b"ID3audio"


def test_no_key_means_no_voice_and_no_call():
    post = Recorder()
    with pytest.raises(VoiceUnavailable):
        ElevenLabsVoice(post, key=" ").speak("Hello.", "wizard")
    assert post.calls == []


def test_a_failed_call_means_no_voice():
    def broken(_text: str, _voice_id: str, _model_id: str, _speed: float) -> bytes:
        raise urllib.error.URLError("down")

    with pytest.raises(VoiceUnavailable):
        ElevenLabsVoice(broken, key="k").speak("Hello.", "wizard")


def test_the_request_sends_only_the_text_and_model_with_the_key_in_a_header():
    seen: list[urllib.request.Request] = []

    def urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        seen.append(request)
        return io.BytesIO(b"ID3audio")

    assert post_speech("Hello.", "voice1", "eleven_flash_v2_5", "secret", 1.1, urlopen) == b"ID3audio"
    request = seen[0]
    assert request.full_url.startswith("https://api.elevenlabs.io/v1/text-to-speech/voice1?")
    assert request.get_header("Xi-api-key") == "secret"
    assert json.loads(request.data) == {
        "text": "Hello.",
        "model_id": "eleven_flash_v2_5",
        "voice_settings": {"speed": 1.1},
    }


def test_speak_route_returns_mp3():
    post = Recorder()
    app.dependency_overrides[get_voice] = lambda: ElevenLabsVoice(post, key="k")
    try:
        response = client.post("/speak", json={"text": "Behold!", "guide": "librarian"})
    finally:
        app.dependency_overrides.pop(get_voice, None)
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"ID3audio"
    assert post.calls == [
        ("[excited] Behold!", VOICE_IDS["librarian"], MODEL_IDS["librarian"], SPEEDS["librarian"])
    ]


def test_speak_route_is_503_without_a_key():
    app.dependency_overrides[get_voice] = lambda: ElevenLabsVoice(Recorder(), key="")
    try:
        response = client.post("/speak", json={"text": "Behold!", "guide": "wizard"})
    finally:
        app.dependency_overrides.pop(get_voice, None)
    assert response.status_code == 503


@pytest.mark.parametrize("body", [
    {"text": "Hi", "guide": "dragon"},
    {"text": "x" * 2001, "guide": "wizard"},
    {"text": "Hi", "guide": "wizard", "voice_id": "other"},
])
def test_speak_route_rejects_other_guides_long_text_and_extra_fields(body):
    assert client.post("/speak", json=body).status_code == 422
