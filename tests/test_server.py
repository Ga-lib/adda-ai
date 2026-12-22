"""Runs the real server as a separate process, with a fake provider on localhost."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def provider():
    """Sends one piece, then waits until the test has seen it."""
    first_piece_seen = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(200)
            self.end_headers()
            self.piece("Hel")
            if first_piece_seen.wait(10):
                self.piece("lo")
                self.wfile.write(b"data: [DONE]\n\n")

        def piece(self, text):
            chunk = {"choices": [{"delta": {"content": text}}]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", first_piece_seen
    server.shutdown()
    server.server_close()


@contextmanager
def running_server(env):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)]
    process = subprocess.Popen(command, cwd=ROOT, env=env)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=15) as client:
            for _ in range(100):
                assert process.poll() is None, "the server stopped early"
                try:
                    client.get("/health")
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                pytest.fail("the server did not start")
            client.post("/api/login", json={"code": "test-code"}).raise_for_status()
            yield client
    finally:
        process.terminate()
        process.wait(10)


def test_reply_streams_live_and_history_survives_a_restart(provider, tmp_path):
    url, first_piece_seen = provider
    env = {
        **os.environ,
        "ADDA_LLM_URL": url,
        "ADDA_LLM_KEY": "",
        "ADDA_ACCESS_CODE": "test-code",
        "ADDA_DB": str(tmp_path / "adda.db"),
    }
    with running_server(env) as client:
        events = []
        with client.stream("POST", "/api/chat", json={"message": "Hi"}) as response:
            for line in response.iter_lines():
                if line:
                    events.append(json.loads(line[6:]))
                if events and events[-1] == {"delta": "Hel"}:
                    first_piece_seen.set()
        assert events == [
            {"conversation_id": 1}, {"delta": "Hel"}, {"delta": "lo"}, {"done": True}
        ]

    with running_server(env) as client:
        rows = client.get("/api/conversations/1").json()
        assert [row["content"] for row in rows] == ["Hi", "Hello"]


def test_partial_reply_is_kept_when_the_client_leaves(provider, tmp_path):
    url, _ = provider
    env = {
        **os.environ,
        "ADDA_LLM_URL": url,
        "ADDA_LLM_KEY": "",
        "ADDA_ACCESS_CODE": "test-code",
        "ADDA_DB": str(tmp_path / "adda.db"),
    }
    with running_server(env) as client:
        with client.stream("POST", "/api/chat", json={"message": "Hi"}) as response:
            for line in response.iter_lines():
                if "Hel" in line:
                    break
        for _ in range(50):
            rows = client.get("/api/conversations/1").json()
            if len(rows) == 2:
                break
            time.sleep(0.1)
        assert [row["content"] for row in rows] == ["Hi", "Hel"]
