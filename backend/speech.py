"""Speech to text through the model provider."""

import httpx

from backend.config import Settings
from backend.llm import TIMEOUT, ask, check_status, readable_problems, sign_in

MAX_BYTES = 10 * 1024 * 1024
# What browsers record, and the file ending the provider expects.
KINDS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}


async def write_down(
    audio: bytes,
    kind: str,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """The words in a recording, or "" when there are none."""
    heard = await transcribe(audio, kind, settings, transport)
    # Short Bangla is sometimes taken for Hindi or another neighbour.
    if heard and str(heard.get("language")).lower() not in ("bengali", "bangla", "english"):
        heard = await transcribe(audio, kind, settings, transport, language="bn")
    segments = heard.get("segments") or []
    if segments and all(part.get("no_speech_prob", 0) > 0.6 for part in segments):
        return ""
    text = str(heard.get("text") or "").strip()
    return text if any(map(str.isalnum, text)) else ""  # noise can come back as "."


async def transcribe(
    audio: bytes,
    kind: str,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None,
    **options: str,
) -> dict:
    with readable_problems():
        async with (
            httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client,
            ask(
                client,
                f"{settings.url}/audio/transcriptions",
                headers=sign_in(settings),
                files={"file": (f"speech.{KINDS[kind]}", audio, kind)},
                data={
                    "model": settings.speech_model,
                    "response_format": "verbose_json",
                    "temperature": "0",
                    **options,
                },
            ) as response,
        ):
            if response.status_code == 400:  # too short to hold any speech
                return {}
            check_status(response)
            await response.aread()
            return dict(response.json())
