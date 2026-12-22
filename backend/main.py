import json
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from backend import auth, config, db
from backend.llm import ProviderError, stream_reply


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    auth.check_setup()
    yield


app = FastAPI(title="Adda", lifespan=lifespan)
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_login)])
llm_transport = None  # tests put a fake provider here


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)
    ]
    conversation_id: int | None = None


def event(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.post("/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    settings = config.load()
    conversation_id = request.conversation_id
    if conversation_id is None:
        conversation_id = db.create_conversation(settings.db)
    elif not db.conversation_exists(settings.db, conversation_id):
        raise HTTPException(404, "Conversation not found")
    db.add_message(settings.db, conversation_id, "user", request.message)
    return StreamingResponse(
        reply_events(conversation_id, settings),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


async def reply_events(
    conversation_id: int, settings: config.Settings
) -> AsyncIterator[str]:
    yield event({"conversation_id": conversation_id})
    messages = db.list_messages(settings.db, conversation_id)
    pieces: list[str] = []
    result: dict = {"done": True}
    try:
        async with aclosing(
            stream_reply(messages, settings, llm_transport)
        ) as reply:
            async for piece in reply:
                pieces.append(piece)
                yield event({"delta": piece})
        if not pieces:
            result = {"error": "The model sent an empty reply."}
    except ProviderError as error:
        result = {"error": str(error)}
    finally:
        # Also runs when the client leaves midway, so a partial reply is kept.
        if pieces:
            db.add_message(settings.db, conversation_id, "assistant", "".join(pieces))
    yield event(result)


@api.get("/conversations")
def conversations() -> list[dict]:
    return db.list_conversations(config.load().db)


@api.get("/conversations/{conversation_id}")
def conversation(conversation_id: int) -> list[dict]:
    path = config.load().db
    if not db.conversation_exists(path, conversation_id):
        raise HTTPException(404, "Conversation not found")
    return db.list_messages(path, conversation_id)


app.include_router(auth.router)
app.include_router(api)

WEB = config.ROOT / "web" / "dist"
if WEB.is_dir():  # built by `npm run build` in web/
    app.mount("/", StaticFiles(directory=WEB, html=True))
