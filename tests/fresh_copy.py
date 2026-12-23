"""Follows the README on a clean computer. Run: python tests/fresh_copy.py

Runs the commands of "Run on your own computer" in an empty folder, answers the two
questions, then opens the page, logs in and chats. A fake provider answers.
"""

import http.cookiejar
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDRESS = "http://127.0.0.1:8000"
CODE = "a-fresh-code"
browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def get(path: str, body: dict | None = None) -> str:
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(ADDRESS + path, data, {"content-type": "application/json"})
    with browser.open(request, timeout=20) as response:
        return response.read().decode()


def begin(command: str, folder: Path, answers: str) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["ADDA_LLM_URL"] = "http://127.0.0.1:8099"
    process = subprocess.Popen(
        command,
        shell=True,
        cwd=folder,
        env=env,
        stdin=subprocess.PIPE,
        text=True,
        start_new_session=os.name != "nt",
    )
    process.stdin.write(answers)
    process.stdin.close()
    started = time.time()
    while time.time() - started < 240:
        assert process.poll() is None, "Adda stopped"
        try:
            get("/health")
        except OSError:
            time.sleep(0.5)
            continue
        print(f"--- ready after {time.time() - started:.0f} s", flush=True)
        return process
    raise SystemExit("Adda did not start")


def end(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], check=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    process.wait(20)
    for _ in range(40):  # the server itself can take a moment longer
        try:
            get("/health")
        except OSError:
            return
        time.sleep(0.5)
    raise SystemExit("Adda did not stop")


def main() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Run on your own computer")[1]
    *steps, last = re.search(r"```\n(.+?)\n```", section, re.S)[1].splitlines()
    folder = Path(tempfile.mkdtemp())
    provider = subprocess.Popen([sys.executable, ROOT / "tests" / "fake_provider.py"])
    try:
        for step in steps:
            print(f"--- {step}", flush=True)
            if step.startswith("cd "):
                folder /= step[3:]
            else:
                subprocess.run(step, shell=True, cwd=folder, check=True)
        print(f"--- {last}", flush=True)
        adda = begin(last, folder, f"a-fresh-key\n{CODE}\n")
        try:
            script = re.search(r'src="(/assets/[^"]+)"', get("/"))[1]
            assert len(get(script)) > 10_000
            get("/api/login", {"code": CODE})
            reply = get("/api/chat", {"message": "How do I cook khichuri?"})
            assert '"done": true' in reply and "lentils" in reply, reply
        finally:
            end(adda)
        print("--- again, with nothing to answer", flush=True)
        adda = begin(last, folder, "")
        try:
            get("/api/login", {"code": CODE})
            assert "khichuri" in get("/api/conversations")
        finally:
            end(adda)
        print("--- a fresh copy works")
    finally:
        provider.kill()


main()
