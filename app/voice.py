"""Read a guide's reply aloud with ElevenLabs. Tests pass in a fake post."""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Literal

from app.rules.voice import spoken_text

SPEECH_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_64"
# Flash costs half the credits of the other models for each character.
MODEL_ID = "eleven_flash_v2_5"

Guide = Literal["wizard", "librarian"]

# Both are recorded voices from the ElevenLabs voice library: "Old Wizard" and, for the librarian,
# "Maria Moody | Grandmotherly Storykeeper". Recorded voices read more naturally than designed ones.
VOICE_IDS: dict[Guide, str] = {
    "wizard": "JoYo65swyP8hH6fVMeTO",
    "librarian": "wGcFBfKz5yUQqhqr0mVy",
}
# ElevenLabs speaking speed, 0.7 to 1.2, where 1.0 is the voice's own pace. Both guides are a little brisker; the librarian's voice is slow by nature.
SPEEDS: dict[Guide, float] = {
    "wizard": 1.1,
    "librarian": 1.2,
}

UrlOpen = Callable[..., Any]


class VoiceUnavailable(Exception):
    """No audio could be made. The page then stays silent."""


def speech_body(text: str, speed: float = 1.0) -> dict[str, Any]:
    """Return the JSON body for one reply. The key is not in the body."""
    return {"text": text, "model_id": MODEL_ID, "voice_settings": {"speed": speed}}


def post_speech(
    text: str, voice_id: str, key: str, speed: float = 1.0, urlopen: UrlOpen = urllib.request.urlopen
) -> bytes:
    """POST one reply and return the MP3 bytes."""
    request = urllib.request.Request(
        SPEECH_URL.format(voice_id=voice_id),
        data=json.dumps(speech_body(text, speed)).encode(),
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


class ElevenLabsVoice:
    """The voice the guide speaks with. Off when ELEVENLABS_API_KEY is empty."""

    def __init__(
        self, post: Callable[[str, str, float], bytes] | None = None, *, key: str | None = None
    ) -> None:
        self._key = os.environ.get("ELEVENLABS_API_KEY", "") if key is None else key
        self._post = post or (lambda text, voice_id, speed: post_speech(text, voice_id, self._key, speed))

    def speak(self, reply: str, guide: Guide) -> bytes:
        """Return MP3 audio of the reply in the guide's voice, or raise VoiceUnavailable."""
        text = spoken_text(reply)
        if not self._key.strip() or not text:
            raise VoiceUnavailable
        try:
            return self._post(text, VOICE_IDS[guide], SPEEDS[guide])
        except VoiceUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError) as error:
            raise VoiceUnavailable from error
