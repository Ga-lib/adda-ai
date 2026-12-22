import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

import httpx

from backend.config import Settings

SYSTEM_PROMPT = (
    "You are Adda, a helpful assistant. Answer in the language the user writes in,"
    " Bangla or English. Be clear and brief."
)
HISTORY_CHARS = 6000
TIMEOUT = httpx.Timeout(60, connect=10)
MAX_WAIT = 5  # seconds


class ProviderError(Exception):
    """A problem with the model provider. The text is safe to show to the user."""


def recent(messages: list[dict]) -> list[dict]:
    """The newest messages that fit the limit, starting with a user message."""
    kept, total = [], 0
    for message in reversed(messages):
        total += len(message["content"])
        if kept and total > HISTORY_CHARS:
            break
        kept.append({"role": message["role"], "content": message["content"]})
    kept.reverse()
    while kept and kept[0]["role"] != "user":
        kept.pop(0)
    return kept


def sign_in(settings: Settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.key}"} if settings.key else {}


def check_status(response: httpx.Response) -> None:
    if response.status_code == 200:
        return
    if response.status_code == 401:
        raise ProviderError("The model provider refused the API key. Check ADDA_LLM_KEY.")
    if response.status_code == 429:
        wait = response.headers.get("retry-after", "")
        hint = f"Try again in {wait} seconds." if wait.isdigit() else "Try again later."
        raise ProviderError(f"The model provider's usage limit is reached. {hint}")
    raise ProviderError(f"The model provider returned an error ({response.status_code}).")


@contextmanager
def readable_problems() -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException:
        raise ProviderError("The model provider took too long to answer.") from None
    except httpx.ConnectError:
        raise ProviderError("Cannot connect to the model provider.") from None
    except httpx.HTTPError:
        raise ProviderError("The connection to the model provider broke.") from None
    except (ValueError, AttributeError, TypeError):
        raise ProviderError("The model provider sent an unreadable reply.") from None


@asynccontextmanager
async def ask(client: httpx.AsyncClient, url: str, **request) -> AsyncIterator[httpx.Response]:
    """Sends the request. If the provider asks for a short pause, waits and tries once more."""
    async with client.stream("POST", url, **request) as response:
        wait = response.headers.get("retry-after", "")
        if response.status_code != 429 or not wait.isdigit() or int(wait) > MAX_WAIT:
            yield response
            return
    await asyncio.sleep(int(wait))
    async with client.stream("POST", url, **request) as response:
        yield response


async def lines(response: httpx.Response) -> AsyncIterator[str]:
    # Not aiter_lines(): it also splits on characters such as U+2028 inside the text.
    buffer = b""
    async for block in response.aiter_bytes():
        *complete, buffer = (buffer + block).split(b"\n")
        for line in complete:
            yield line.decode("utf-8", "replace")
    if buffer:
        yield buffer.decode("utf-8", "replace")


async def stream_reply(
    messages: list[dict],
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[str]:
    body = {
        "model": settings.model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *recent(messages)],
        "stream": True,
        "max_tokens": 1024,
        "temperature": 0.2,
    }
    if settings.reasoning_effort:
        body["reasoning_effort"] = settings.reasoning_effort

    finished = False
    with readable_problems():
        async with (
            httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client,
            ask(
                client, f"{settings.url}/chat/completions", json=body, headers=sign_in(settings)
            ) as response,
        ):
            check_status(response)
            async for line in lines(response):
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                chunk = json.loads(data)
                if chunk.get("error"):
                    raise ProviderError("The model provider reported an error.")
                if not chunk.get("choices"):
                    continue
                choice = chunk["choices"][0]
                if text := (choice.get("delta") or {}).get("content"):
                    yield text
                finished = finished or bool(choice.get("finish_reason"))
    if not finished:
        raise ProviderError("The reply was cut off.")
