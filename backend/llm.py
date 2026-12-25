import asyncio
import json
import re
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
# Groq sometimes refuses with plenty of the limit left, and does not say how long to wait.
PAUSES = (2, 5, 10)  # seconds


class ProviderError(Exception):
    """A problem with the model provider. The text is safe to show to the user."""


class ToolsRefused(ProviderError):
    """The model or server could not handle tools. The same question works without them."""


def system_prompt(memories: list[str], file_names: list[str] = ()) -> str:
    prompt = SYSTEM_PROMPT
    if file_names:
        names = ", ".join(json.dumps(name, ensure_ascii=False) for name in file_names)
        prompt += (
            f"\n\nThe user has added these files: {names}. You can read them with"
            " search_files. For each new question they could cover, search before you answer,"
            " even if you searched earlier in this chat."
        )
    if memories:
        facts = "\n".join(f"- {fact}" for fact in memories)
        prompt += f"\n\nFacts the user asked you to remember:\n{facts}"
    return prompt


def recent(messages: list[dict]) -> list[dict]:
    """The newest messages that fit the limit, starting with a user message."""
    kept, total = [], 0
    for message in reversed(messages):
        content = message["content"]
        if message.get("sources"):
            # The passages are not sent again. With the marks left in, the model copies them
            # and answers the next question without looking in the files.
            content = re.sub(r"\s*\[[\d\s,]+\]", "", content)
        total += len(content)
        if kept and total > HISTORY_CHARS:
            break
        kept.append({"role": message["role"], "content": content})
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


def pause(response: httpx.Response, tries: int) -> int | None:
    """Seconds to wait before asking again, or None to use this response."""
    if response.status_code != 429:
        return None
    wait = response.headers.get("retry-after", "")
    if wait.isdigit():
        return int(wait) if tries == 0 and int(wait) <= MAX_WAIT else None
    return PAUSES[tries] if tries < len(PAUSES) else None


@asynccontextmanager
async def ask(client: httpx.AsyncClient, url: str, **request) -> AsyncIterator[httpx.Response]:
    """Sends the request. If the provider is busy for a moment, waits and tries again."""
    tries = 0
    while True:
        async with client.stream("POST", url, **request) as response:
            wait = pause(response, tries)
            if wait is None:
                yield response
                return
        await asyncio.sleep(wait)
        tries += 1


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
    *,
    memories: list[str] = (),
    file_names: list[str] = (),
    tools: list[dict] = (),
    steps: list[dict] = (),
    last: bool = False,
) -> AsyncIterator[str | list[dict]]:
    """Yields the text as it arrives, then the tool calls, if there are any.

    `steps` holds this reply's earlier tool calls and their results. With `last`, the
    model has to answer now.
    """
    system = {"role": "system", "content": system_prompt(memories, file_names)}
    body = {
        "model": settings.model,
        "messages": [system, *recent(messages), *steps],
        "stream": True,
        "max_tokens": 1024,
        "temperature": 0.2,
    }
    if tools:
        body["tools"] = list(tools)
        body["tool_choice"] = "none" if last else "auto"
    if settings.reasoning_effort:
        body["reasoning_effort"] = settings.reasoning_effort

    finished = False
    calls: dict[int, dict] = {}
    with readable_problems():
        async with (
            httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client,
            ask(
                client, f"{settings.url}/chat/completions", json=body, headers=sign_in(settings)
            ) as response,
        ):
            if tools and response.status_code == 400:
                raise ToolsRefused("The model could not use its tools.")
            check_status(response)
            async for line in lines(response):
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    finished = True
                    break
                chunk = json.loads(data)
                if error := chunk.get("error"):
                    if tools and "tool" in str(error):
                        raise ToolsRefused("The model could not use its tools.")
                    raise ProviderError("The model provider reported an error.")
                if not chunk.get("choices"):
                    continue
                choice = chunk["choices"][0]
                delta = choice.get("delta") or {}
                if text := delta.get("content"):
                    yield text
                for part in delta.get("tool_calls") or []:
                    add_part(calls, part)
                finished = finished or bool(choice.get("finish_reason"))
    if not finished:
        raise ProviderError("The reply was cut off.")
    if calls:
        yield [calls[index] for index in sorted(calls)]


def add_part(calls: dict[int, dict], part: dict) -> None:
    """Tool calls can arrive in pieces, like text."""
    index = part.get("index", 0)
    call = calls.setdefault(
        index,
        {"id": f"call_{index}", "type": "function", "function": {"name": "", "arguments": ""}},
    )
    call["id"] = part.get("id") or call["id"]
    function = part.get("function") or {}
    call["function"]["name"] += function.get("name") or ""
    call["function"]["arguments"] += function.get("arguments") or ""
