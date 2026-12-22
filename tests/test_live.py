import json
import os

import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ADDA_LLM_KEY"), reason="ADDA_LLM_KEY is not set")
def test_real_provider_streams_a_reply(monkeypatch, tmp_path):
    monkeypatch.setenv("ADDA_DB", str(tmp_path / "adda.db"))
    client = TestClient(app, cookies={auth.COOKIE: auth.session_token()})
    response = client.post(
        "/api/chat", json={"message": "এক বাক্যে বলো: বাংলাদেশের রাজধানী কী?"}
    )
    events = [json.loads(part[6:]) for part in response.text.split("\n\n") if part]
    print("".join(e.get("delta", "") for e in events))
    assert events[-1] == {"done": True}, events[-1]
    assert any("delta" in e for e in events)
