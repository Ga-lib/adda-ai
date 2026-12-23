"""Sets Adda up and starts it. Run: uv run start.py"""

import argparse
import getpass
import hashlib
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
ENV = ROOT / ".env"
NOT_SOURCE = {"node_modules", "dist", "shots", "test-results"}
NODE = 22
SHORTEST_CODE = 8


def ask(question: str, hidden: bool = False) -> str:
    try:
        if hidden and sys.stdin.isatty():
            return getpass.getpass(question).strip()
        return input(question).strip()
    except EOFError:
        sys.exit("\nAdda needs an answer to continue. Run this again in a terminal.")


def first_settings() -> None:
    """Asks for the key and the access code once, and keeps them in .env."""
    if ENV.exists() or os.environ.get("ADDA_LLM_KEY"):
        return
    print("\nWelcome to Adda. Two questions, only this once.\n")
    print("1. Your Groq API key. Make a free one at https://console.groq.com/keys")
    while not (key := ask("   Paste it here (it stays hidden): ", hidden=True)):
        pass
    print("\n2. An access code, which opens Adda in the browser.")
    while True:
        code = ask(f"   At least {SHORTEST_CODE} characters, or press Enter to get one: ")
        if not code or len(code) >= SHORTEST_CODE:
            break
        print("   That is too short.")
    if not code:
        code = secrets.token_hex(5)
        print(f"   Your access code is {code}")
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("\nADDA_LLM_KEY=\n", f"\nADDA_LLM_KEY={key}\n")
    text = text.replace("\nADDA_ACCESS_CODE=\n", f"\nADDA_ACCESS_CODE={code}\n")
    ENV.touch(mode=0o600)
    ENV.write_text(text, encoding="utf-8")
    print("\nSaved in the file .env, on this computer only.\n")


def read_settings() -> None:
    """Puts .env into the environment. What is already set there wins."""
    if not ENV.exists():
        return
    for line in ENV.read_text(encoding="utf-8").splitlines():
        name, equals, value = line.partition("=")
        name = name.strip()
        if equals and not name.startswith("#") and not os.environ.get(name):
            os.environ[name] = value.strip().strip("\"'")


def fingerprint(*files: Path) -> str:
    total = hashlib.sha256()
    for file in sorted(files):
        total.update(file.relative_to(WEB).as_posix().encode() + b"\0" + file.read_bytes())
    return total.hexdigest()


def source_files() -> list[Path]:
    kept = [path for path in WEB.iterdir() if path.name not in NOT_SOURCE]
    inside = [file for path in kept if path.is_dir() for file in path.rglob("*")]
    return [file for file in [*kept, *inside] if file.is_file()]


def build_web_app() -> None:
    """Builds the web app the first time, and again after an update."""
    built = WEB / "node_modules" / ".adda-built"
    now = fingerprint(*source_files())
    if (WEB / "dist").is_dir() and built.is_file() and built.read_text() == now:
        return
    node, npm = shutil.which("node"), shutil.which("npm")
    version = subprocess.run([node, "--version"], capture_output=True, text=True) if node else None
    if not npm or not version or int(version.stdout.strip("v\n").split(".")[0]) < NODE:
        sys.exit(f"Adda needs Node.js {NODE} or newer. Get it from https://nodejs.org")
    print("Building the web app. This can take a minute.", flush=True)
    for step in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
        if subprocess.run([npm, *step], cwd=WEB).returncode:
            sys.exit("The web app was not built. The reason is above.")
    built.write_text(now)


def open_browser(address: str) -> None:
    for _ in range(60):
        time.sleep(0.5)
        try:
            urllib.request.urlopen(f"{address}/health", timeout=2).close()
        except OSError:
            continue
        webbrowser.open(address)
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Sets Adda up and starts it.")
    parser.add_argument("--port", type=int, default=8000)
    port = parser.parse_args().port
    address = f"http://127.0.0.1:{port}"
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(
                f"Something already runs at {address}. If it is not Adda, choose another"
                f" port: uv run start.py --port {port + 1}"
            )
    first_settings()
    read_settings()
    build_web_app()
    print(f"\nAdda is starting at {address}. Press Ctrl+C here to stop it.\n", flush=True)
    if sys.stdin.isatty():
        threading.Thread(target=open_browser, args=(address,), daemon=True).start()

    import uvicorn

    uvicorn.run("backend.main:app", port=port)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
