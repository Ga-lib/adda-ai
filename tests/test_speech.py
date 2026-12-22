import httpx
import pytest
from fastapi.testclient import TestClient
from test_chat import KEY, client, provider  # noqa: F401

from backend import main, speech


def heard(text, language="Bengali", silence=0.01):
    segments = [{"no_speech_prob": silence}]
    return httpx.Response(200, json={"text": text, "language": language, "segments": segments})


def talk(client, audio=b"sound", kind="audio/webm;codecs=opus"):
    return client.post("/api/speech", content=audio, headers={"Content-Type": kind})


def test_speech_becomes_text(client, provider):
    provider.reply = heard(" আজ বৃষ্টি হবে? ")
    assert talk(client).json() == {"text": "আজ বৃষ্টি হবে?"}
    [request] = provider.requests
    assert request.url.path.endswith("/audio/transcriptions")
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert b"whisper-large-v3" in request.content and b"speech.webm" in request.content
    assert b'name="language"' not in request.content


def test_iphone_recordings_are_accepted(client, provider):
    provider.reply = heard("Hello", "English")
    assert talk(client, kind="audio/mp4").json() == {"text": "Hello"}
    assert b"speech.mp4" in provider.requests[0].content


def test_another_language_is_heard_again_as_bangla(client, provider):
    provider.reply = heard("आज बारिश होगी", "Hindi")
    assert talk(client).status_code == 200
    first, second = provider.requests
    assert b'name="language"' not in first.content
    assert b'name="language"\r\n\r\nbn\r\n' in second.content


@pytest.mark.parametrize(
    "reply",
    [
        heard("", "English"),
        heard(" .", "English", 0.2),
        heard("Thank you.", "English", 0.9),
        httpx.Response(400),
    ],
)
def test_silence_is_not_turned_into_words(client, provider, reply):
    provider.reply = reply
    response = talk(client)
    assert response.status_code == 422 and "did not hear" in response.json()["detail"]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (httpx.Response(429, headers={"retry-after": "60"}), "60 seconds"),
        (httpx.Response(401), "API key"),
        (httpx.ConnectError("x"), "Cannot connect"),
        (httpx.Response(200, content=b"not json"), "unreadable"),
    ],
)
def test_provider_problems_are_explained(client, provider, reply, expected):
    provider.reply = reply
    response = talk(client)
    assert response.status_code == 502 and expected in response.json()["detail"]


def test_unusable_recordings_never_reach_the_provider(client, provider, monkeypatch):
    assert talk(client, kind="text/plain").status_code == 415
    monkeypatch.setattr(speech, "MAX_BYTES", 10)
    assert talk(client, b"x" * 11).status_code == 413
    assert talk(TestClient(main.app)).status_code == 401
    assert provider.requests == []
