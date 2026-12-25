import httpx
import pytest
from fastapi.testclient import TestClient
from test_chat import chat, history, provider  # noqa: F401
from test_files import upload

from backend import auth, demo, main


@pytest.fixture
def visit(provider, monkeypatch):
    monkeypatch.setenv("ADDA_DEMO", "yes")
    monkeypatch.setenv("ADDA_ACCESS_CODE", "the-owners-code")
    demo.spent.clear()

    def enter(address="1.1.1.1"):
        visitor = TestClient(main.app, headers={"cf-connecting-ip": address})
        assert visitor.post("/api/login", json={}).status_code == 204
        return visitor

    yield enter
    demo.close()
    demo.spent.clear()


def test_the_demo_is_off_unless_chosen(provider):
    stranger = TestClient(main.app)
    assert stranger.get("/api/demo").json() is None
    assert stranger.post("/api/login", json={}).status_code == 401


def test_visitors_never_see_each_other(visit, tmp_path):
    first, second = visit(), visit()
    chat(first, "Hello")
    assert [m[1] for m in history(first)] == ["Hello", "Hello"]
    assert second.get("/api/conversations").json() == []
    assert second.get("/api/conversations/1").status_code == 404
    assert len(first.get("/api/documents").json()) == 2
    assert not (tmp_path / "new" / "adda.db").exists()  # the owner's own database


@pytest.mark.parametrize("cookie", [None, "", "guess", "owner"])
def test_a_visit_needs_its_own_cookie(visit, cookie):
    visit()
    stranger = TestClient(main.app)
    if cookie is not None:
        value = auth.session_token() if cookie == "owner" else cookie
        stranger.cookies.set(auth.COOKIE, value)
    assert stranger.get("/api/conversations").status_code == 401
    assert stranger.post("/api/chat", json={"message": "Hi"}).status_code == 401


def test_leaving_deletes_everything(visit):
    visitor = visit()
    [path] = [v.path for v in demo.visitors.values()]
    token = visitor.cookies[auth.COOKIE]
    assert path.exists()
    visitor.post("/api/logout")
    assert not path.exists()
    visitor.cookies.set(auth.COOKIE, token)
    assert visitor.get("/api/conversations").status_code == 401


def test_time_runs_out_and_the_chats_are_deleted(visit):
    visitor = visit()
    [kept] = demo.visitors.values()
    kept.started -= demo.MINUTES * 60
    assert visitor.get("/api/conversations").status_code == 401
    demo.sweep()
    assert kept.path.exists()  # a last reply may still be on its way
    kept.started -= demo.GRACE + 1
    late = kept.path.with_name("late.db")
    late.write_bytes(b"")
    demo.sweep()
    assert not kept.path.exists() and not late.exists() and demo.visitors == {}


def test_a_visitor_has_a_few_messages(visit, provider):
    visitor = visit()
    for _ in range(demo.MESSAGES):
        assert chat(visitor)[-1] == {"done": True}
    asked = len(provider.requests)
    assert "last message" in chat(visitor)[-1]["error"]
    assert len(provider.requests) == asked


def test_new_visits_do_not_get_round_the_limits(visit, provider, monkeypatch):
    for _ in range(demo.ADDRESS_MESSAGES):
        assert chat(visit())[-1] == {"done": True}
    assert "tomorrow" in chat(visit())[-1]["error"]
    assert chat(visit("2.2.2.2"))[-1] == {"done": True}
    monkeypatch.setattr(demo, "DAY_MESSAGES", len(demo.spent))
    assert "tomorrow" in chat(visit("3.3.3.3"))[-1]["error"]


def test_recordings_are_limited(visit, provider):
    visitor = visit()
    provider.reply = httpx.Response(200, json={"text": "Hello", "language": "english"})
    sent = [
        visitor.post("/api/speech", content=b"x", headers={"content-type": "audio/webm"})
        for _ in range(demo.RECORDINGS + 1)
    ]
    assert [r.status_code for r in sent] == [200] * demo.RECORDINGS + [429]


def test_no_uploads_and_no_crowds(visit, monkeypatch):
    visitor = visit()
    assert upload(visitor, "recipe-book.pdf").status_code == 403
    monkeypatch.setattr(demo, "MAX_VISITORS", 1)
    assert TestClient(main.app).post("/api/login", json={}).status_code == 503
