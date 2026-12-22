import json
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from starlette.datastructures import UploadFile

from backend import auth, config, db, files, speech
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
    use_files: bool = False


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
        reply_events(conversation_id, settings, request.use_files),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


async def reply_events(
    conversation_id: int, settings: config.Settings, use_files: bool
) -> AsyncIterator[str]:
    yield event({"conversation_id": conversation_id})
    messages = db.list_messages(settings.db, conversation_id)
    passages: list[dict] = []
    if use_files:
        question = messages[-1]["content"]
        passages = files.search(settings.db, messages)
        if not passages:
            answer = files.not_found(question)
            db.add_message(settings.db, conversation_id, "assistant", answer)
            yield event({"delta": answer})
            yield event({"done": True})
            return
        messages[-1]["content"] = files.prompt(question, passages)
    pieces: list[str] = []
    sources: list[dict] = []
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
            answer = "".join(pieces)
            sources = files.cited(answer, passages)
            db.add_message(settings.db, conversation_id, "assistant", answer, sources)
    if sources:
        yield event({"sources": sources})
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


@api.get("/documents")
def documents() -> list[dict]:
    return files.list_all(config.load().db)


# The body is read here, not by FastAPI, so nothing is read before the login check.
@api.post("/documents", status_code=201)
async def add_document(request: Request) -> dict:
    too_large = HTTPException(413, "This file is larger than 20 MB.")
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > files.MAX_BYTES + 10_000:
        raise too_large
    async with request.form(max_files=1) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(422, "Choose a file first.")
        name, data = upload.filename or "", await upload.read()
    if len(data) > files.MAX_BYTES:
        raise too_large
    try:
        return await run_in_threadpool(files.add, config.load().db, name, data)
    except files.FileProblem as problem:
        raise HTTPException(422, str(problem)) from None


@api.delete("/documents/{document_id}", status_code=204)
def remove_document(document_id: int) -> None:
    if not files.remove(config.load().db, document_id):
        raise HTTPException(404, "File not found")



@api.post("/speech")
async def write_down(request: Request) -> dict[str, str]:
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in speech.KINDS:
        raise HTTPException(415, "Adda cannot use this kind of recording.")
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > speech.MAX_BYTES:
        raise HTTPException(413, "This recording is too long.")
    try:
        text = await speech.write_down(
            await request.body(), kind, config.load(), llm_transport
        )
    except ProviderError as problem:
        raise HTTPException(502, str(problem)) from None
    if not text:
        raise HTTPException(422, "Adda did not hear any words. Try again.")
    return {"text": text}


app.include_router(auth.router)
app.include_router(api)

WEB = config.ROOT / "web" / "dist"
if WEB.is_dir():  # built by `npm run build` in web/
    app.mount("/", StaticFiles(directory=WEB, html=True))
