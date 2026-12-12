"""Read a guide's reply aloud with ElevenLabs. Tests pass in a fake post."""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Literal

from app.rules.voice import acted_text, spoken_text

SPEECH_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_64"
Guide = Literal["wizard", "librarian"]

# Flash costs half the credits of v3 for each character. v3 is more expressive and takes acting
# cues such as [warmly]; on Flash the librarian sounded flat, so only she uses v3.
MODEL_IDS: dict[Guide, str] = {
    "wizard": "eleven_flash_v2_5",
    "librarian": "eleven_v3",
}
# The wizard is the recorded library voice "Old Wizard". The librarian is "BookFinder Librarian 2",
# a voice designed in the person's ElevenLabs account, which sounds old and lively on v3.
VOICE_IDS: dict[Guide, str] = {
    "wizard": "JoYo65swyP8hH6fVMeTO",
    "librarian": "I4QqkXKz2um0EjR5ideY",
}
# ElevenLabs speaking speed, 0.7 to 1.2, where 1.0 is the voice's own pace. The wizard is a little brisker.
SPEEDS: dict[Guide, float] = {
    "wizard": 1.1,
    "librarian": 1.0,
}
# The cheaper model, for every guide in a practice run.
FAST_MODEL_ID = "eleven_flash_v2_5"
# Only these models read a cue in square brackets as direction instead of saying it.
CUED_MODELS = {"eleven_v3"}

UrlOpen = Callable[..., Any]


class VoiceUnavailable(Exception):
    """No audio could be made. The page then stays silent."""


def speech_body(text: str, model_id: str, speed: float = 1.0) -> dict[str, Any]:
    """Return the JSON body for one reply. The key is not in the body."""
    return {"text": text, "model_id": model_id, "voice_settings": {"speed": speed}}


def post_speech(
    text: str,
    voice_id: str,
    model_id: str,
    key: str,
    speed: float = 1.0,
    urlopen: UrlOpen = urllib.request.urlopen,
) -> bytes:
    """POST one reply and return the MP3 bytes."""
    request = urllib.request.Request(
        SPEECH_URL.format(voice_id=voice_id),
        data=json.dumps(speech_body(text, model_id, speed)).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            audio = response.read()
    except (urllib.error.URLError, TimeoutError) as error:
        raise VoiceUnavailable from error
    if not isinstance(audio, bytes) or not audio:
        raise VoiceUnavailable
    return audio


# How many spoken lines one process keeps. The guides' fixed lines repeat, so after the first
# visit they come back at once and cost no credits.
CACHED_LINES = 200


class ElevenLabsVoice:
    """The voice the guide speaks with. Off when ELEVENLABS_API_KEY is empty."""

    def __init__(
        self, post: Callable[[str, str, str, float], bytes] | None = None, *, key: str | None = None
    ) -> None:
        self._key = os.environ.get("ELEVENLABS_API_KEY", "") if key is None else key
        self._post = post or (
            lambda text, voice_id, model_id, speed: post_speech(text, voice_id, model_id, self._key, speed)
        )
        self._lines: dict[tuple[str, str, str, float], bytes] = {}

    def speak(self, reply: str, guide: Guide, *, fast: bool = False) -> bytes:
        """Return MP3 audio of the reply in the guide's voice, or raise VoiceUnavailable.

        With fast, the guide's voice uses the cheaper fast model, for practice runs.
        """
        text = spoken_text(reply)
        if not self._key.strip() or not text:
            raise VoiceUnavailable
        model_id = FAST_MODEL_ID if fast else MODEL_IDS[guide]
        if model_id in CUED_MODELS:
            text = acted_text(text)
        line = (text, VOICE_IDS[guide], model_id, SPEEDS[guide])
        if line in self._lines:
            return self._lines[line]
        try:
            audio = self._post(*line)
        except VoiceUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError) as error:
            raise VoiceUnavailable from error
        if len(self._lines) >= CACHED_LINES:
            del self._lines[next(iter(self._lines))]
        self._lines[line] = audio
        return audio
