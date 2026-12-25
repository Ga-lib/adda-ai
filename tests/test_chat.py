import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import auth, main

KEY = "test-key-not-real"


def sse(*chunks, done=True) -> bytes:
    text = "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks)
    return (text + ("data: [DONE]\n\n" if done else "")).encode()


def delta(text: str) -> dict:
    return {"choices": [{"delta": {"content": text}, "finish_reason": None}]}


class Provider:
    def __init__(self):
        self.requests = []
        self.reply = httpx.Response(200, content=sse(delta("Hel"), delta("lo")))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return httpx.Response(
            self.reply.status_code, headers=self.reply.headers, content=self.reply.content
        )

    def sent(self, index=-1) -> list[dict]:
        return json.loads(self.requests[index].content)["messages"]


@pytest.fixture
def provider(monkeypatch, tmp_path):
    for name in ("ADDA_LLM_URL", "ADDA_LLM_MODEL", "ADDA_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ADDA_LLM_KEY", KEY)
    monkeypatch.setenv("ADDA_DB", str(tmp_path / "new" / "adda.db"))
    fake = Provider()
    monkeypatch.setattr(main, "llm_transport", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def client(provider):
    client = TestClient(main.app)
    client.cookies.set(auth.COOKIE, auth.session_token())
    return client


def chat(client, message="Hi", conversation_id=None) -> list[dict]:
    response = client.post(
        "/api/chat", json={"message": message, "conversation_id": conversation_id}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert KEY not in response.text
    return [json.loads(part[6:]) for part in response.text.split("\n\n") if part]


def history(client, conversation_id=1) -> list[tuple[str, str]]:
    rows = client.get(f"/api/conversations/{conversation_id}").json()
    return [(row["role"], row["content"]) for row in rows]


def test_pieces_arrive_in_order_and_are_saved(client, provider):
    assert chat(client, "  Hi  ") == [
        {"conversation_id": 1}, {"delta": "Hel"}, {"delta": "lo"}, {"done": True}
    ]
    assert history(client) == [("user", "Hi"), ("assistant", "Hello")]
    request = provider.requests[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content)["reasoning_effort"] == "none"


def test_bangla_and_unusual_line_breaks_survive(client, provider):
    text = "আমি ভালো আছি।\u2028ধন্যবাদ"
    provider.reply = httpx.Response(200, content=sse(delta(text)))
    assert {"delta": text} in chat(client, "কেমন আছো?")
    assert history(client) == [("user", "কেমন আছো?"), ("assistant", text)]


def test_second_turn_sends_earlier_messages(client, provider):
    chat(client, "First")
    chat(client, "Second", 1)
    assert [m["content"] for m in provider.sent()[1:]] == ["First", "Hello", "Second"]


def test_long_history_is_trimmed_to_start_with_a_user_message(client, provider):
    chat(client, "a" * 3000)
    chat(client, "b" * 2996, 1)  # with the 5-letter reply, one over the limit
    sent = provider.sent()[1:]
    assert [(m["role"], m["content"][0]) for m in sent] == [("user", "b")]


def test_optional_settings_can_be_left_out(client, provider, monkeypatch):
    monkeypatch.setenv("ADDA_LLM_KEY", "")
    monkeypatch.setenv("ADDA_REASONING_EFFORT", "")
    chat(client)
    assert "authorization" not in provider.requests[0].headers
    assert "reasoning_effort" not in json.loads(provider.requests[0].content)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (httpx.Response(401, content=KEY.encode()), "API key"),
        (httpx.Response(429, headers={"retry-after": "7"}), "in 7 seconds"),
        (httpx.Response(429), "Try again later"),
        (httpx.Response(500, content=KEY.encode()), "(500)"),
        (httpx.ConnectError(KEY), "Cannot connect"),
        (httpx.ReadTimeout(KEY), "too long"),
        (httpx.RemoteProtocolError(KEY), "broke"),
        (httpx.Response(200, content=b"data: {oops\n\n"), "unreadable"),
        (httpx.Response(200, content=b"data: [1]\n\n"), "unreadable"),
        (httpx.Response(200, content=sse({"error": {"message": KEY}})), "reported"),
        (httpx.Response(200, content=sse()), "empty"),
    ],
)
def test_provider_problems_give_a_clear_error(client, provider, monkeypatch, reply, expected):
    monkeypatch.setattr("backend.llm.PAUSES", ())
    provider.reply = reply
    events = chat(client)
    assert expected in events[-1]["error"]
    assert history(client) == [("user", "Hi")]


def test_cut_off_reply_is_an_error_and_the_partial_text_is_kept(client, provider):
    provider.reply = httpx.Response(200, content=sse(delta("Half"), done=False))
    assert chat(client)[-1] == {"error": "The reply was cut off."}
    assert history(client) == [("user", "Hi"), ("assistant", "Half")]


def test_finish_reason_is_enough_without_done_marker(client, provider):
    last = {"choices": [{"delta": {}, "finish_reason": "stop"}]}
    provider.reply = httpx.Response(200, content=sse(delta("Hi"), last, done=False))
    assert chat(client)[-1] == {"done": True}


@pytest.mark.parametrize("message", ["", "   ", "x" * 6001])
def test_bad_message_is_rejected(client, provider, message):
    assert client.post("/api/chat", json={"message": message}).status_code == 422
    assert client.get("/api/conversations").json() == []


def test_unknown_conversation_is_404(client, provider):
    response = client.post("/api/chat", json={"message": "Hi", "conversation_id": 9})
    assert response.status_code == 404
    assert client.get("/api/conversations/9").status_code == 404
    assert provider.requests == []


def test_conversations_are_listed_newest_first(client):
    chat(client, "x" * 80)
    chat(client, "Second")
    rows = client.get("/api/conversations").json()
    assert [(row["id"], row["title"]) for row in rows] == [(2, "Second"), (1, "x" * 60)]


@pytest.mark.parametrize("recovers", [True, False])
def test_a_short_provider_pause_is_waited_out_once(client, provider, monkeypatch, recovers):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)
        if recovers:
            provider.reply = answer

    answer = provider.reply
    provider.reply = httpx.Response(429, headers={"retry-after": "2"})
    monkeypatch.setattr("backend.llm.asyncio", SimpleNamespace(sleep=sleep))
    events = chat(client)
    assert waits == [2]
    assert len(provider.requests) == 2
    if recovers:
        assert "".join(e.get("delta", "") for e in events) == "Hello"
    else:
        assert "in 2 seconds" in events[-1]["error"]


@pytest.mark.parametrize("busy", [1, 3, 4])
def test_an_unexplained_refusal_is_tried_again(client, provider, monkeypatch, busy):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)
        if len(waits) == busy:
            provider.reply = answer

    answer = provider.reply
    provider.reply = httpx.Response(429)
    monkeypatch.setattr("backend.llm.asyncio", SimpleNamespace(sleep=sleep))
    last = chat(client)[-1]
    assert waits == [2, 5, 10][:busy]
    assert "later" in last["error"] if busy == 4 else last == {"done": True}
