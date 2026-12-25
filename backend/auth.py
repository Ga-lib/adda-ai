"""One shared access code. A correct code gives the browser a signed cookie.

In the public demo there is no code: each visitor gets a cookie of their own.
"""

import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from dataclasses import replace

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from backend import config, demo

COOKIE = "adda_session"
COOKIE_DAYS = 30
MIN_CODE_LENGTH = 8
MAX_FAILURES = 10
FAILURE_WINDOW = 300  # seconds

generated_code = secrets.token_hex(5)  # used when ADDA_ACCESS_CODE is not set
failures: deque[float] = deque()
router = APIRouter(prefix="/api")


def access_code() -> str:
    return os.environ.get("ADDA_ACCESS_CODE", "").strip() or generated_code


def check_setup() -> None:
    """Runs when the server starts."""
    if demo.on():
        return
    code = access_code()
    if len(code) < MIN_CODE_LENGTH:
        raise RuntimeError(f"ADDA_ACCESS_CODE needs at least {MIN_CODE_LENGTH} characters")
    if code == generated_code:
        print(f"\n  Adda access code: {code}\n", flush=True)


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def session_token() -> str:
    return hmac.new(access_code().encode(), b"adda-session", hashlib.sha256).hexdigest()


def require_login(request: Request) -> config.Settings:
    """The settings to use for this request, with the right person's database."""
    settings, token = config.load(), request.cookies.get(COOKIE, "")
    if demo.on():
        if visitor := demo.find(token):
            return replace(settings, db=visitor.path)
        raise HTTPException(401, "Open the demo first")
    if not same(token, session_token()):
        raise HTTPException(401, "Enter the access code first")
    return settings


def keep(response: Response, request: Request, token: str, seconds: int) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=seconds,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )


class LoginRequest(BaseModel):
    code: str = ""


@router.post("/login", status_code=204)
def login(body: LoginRequest, request: Request, response: Response) -> None:
    if demo.on():
        keep(response, request, demo.start(), demo.MINUTES * 60)
        return
    now = time.monotonic()
    while failures and now - failures[0] > FAILURE_WINDOW:
        failures.popleft()
    if len(failures) >= MAX_FAILURES:
        raise HTTPException(429, "Too many wrong codes. Wait five minutes.")
    if not same(body.code.strip(), access_code()):
        failures.append(now)
        raise HTTPException(401, "Wrong access code")
    keep(response, request, session_token(), COOKIE_DAYS * 24 * 3600)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    if demo.on():
        demo.end(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE)
