import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app

CODE = "চা-and-samosa"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("ADDA_ACCESS_CODE", CODE)
    monkeypatch.setenv("ADDA_DB", str(tmp_path / "adda.db"))
    auth.failures.clear()
    yield TestClient(app)
    auth.failures.clear()


def login(client, code):
    return client.post("/api/login", json={"code": code})


@pytest.mark.parametrize(
    ("method", "path"),
    [("POST", "/api/chat"), ("GET", "/api/conversations"), ("GET", "/api/conversations/1")],
)
@pytest.mark.parametrize("cookie", [None, "", "wrong", CODE.encode().hex()])
def test_everything_private_needs_the_code(client, method, path, cookie):
    if cookie is not None:
        client.cookies.set(auth.COOKIE, cookie)
    assert client.request(method, path).status_code == 401


def test_right_code_opens_and_logout_closes(client):
    response = login(client, f" {CODE} ")
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie
    assert client.get("/api/conversations").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/conversations").status_code == 401


def test_cookie_is_secure_over_https(client):
    client.base_url = "https://testserver"
    assert "secure" in login(client, CODE).headers["set-cookie"].lower()


def test_changing_the_code_ends_old_sessions(client, monkeypatch):
    login(client, CODE)
    monkeypatch.setenv("ADDA_ACCESS_CODE", "another-code")
    assert client.get("/api/conversations").status_code == 401


def test_guessing_is_limited_but_open_sessions_keep_working(client):
    login(client, CODE)
    for _ in range(auth.MAX_FAILURES):
        assert login(client, "wrong").status_code == 401
    assert login(client, CODE).status_code == 429
    assert client.get("/api/conversations").status_code == 200


def test_generated_code_is_printed_and_short_code_is_refused(monkeypatch, capsys):
    monkeypatch.delenv("ADDA_ACCESS_CODE", raising=False)
    auth.check_setup()
    assert auth.generated_code in capsys.readouterr().out
    monkeypatch.setenv("ADDA_ACCESS_CODE", "long-enough-code")
    auth.check_setup()
    assert capsys.readouterr().out == ""
    monkeypatch.setenv("ADDA_ACCESS_CODE", "short")
    with pytest.raises(RuntimeError):
        auth.check_setup()
