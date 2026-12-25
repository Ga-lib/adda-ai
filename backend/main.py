import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from starlette.datastructures import UploadFile

from backend import auth, config, db, demo, files, speech
from backend.llm import ProviderError, ToolsRefused, stream_reply
from backend.tools import Toolbox


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    auth.check_setup()
    if not demo.on():
        yield
        return
    cleaner = asyncio.create_task(keep_clean())
    yield
    cleaner.cancel()
    demo.close()


async def keep_clean() -> None:
    while True:
        await asyncio.sleep(60)
        await run_in_threadpool(demo.sweep)


app = FastAPI(title="Adda", lifespan=lifespan)
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_login)])
Here = Annotated[config.Settings, Depends(auth.require_login)]
llm_transport = None  # tests put a fake provider here


MAX_STEPS = 2  # each step is one more request to the provider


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


@app.get("/api/demo")
def about_the_demo() -> dict[str, int] | None:
    return {"messages": demo.MESSAGES, "minutes": demo.MINUTES} if demo.on() else None


def over_limit(request: Request, kind: str) -> str | None:
    if not demo.on():
        return None
    return demo.spend(request, request.cookies.get(auth.COOKIE, ""), kind)


@api.post("/chat")
def chat(request: ChatRequest, settings: Here, http: Request) -> StreamingResponse:
    conversation_id = request.conversation_id
    if conversation_id is None:
        conversation_id = 0
    elif not db.conversation_exists(settings.db, conversation_id):
        raise HTTPException(404, "Conversation not found")
    if problem := over_limit(http, "message"):
        return StreamingResponse(
            iter([event({"error": problem})]), media_type="text/event-stream"
        )
    conversation_id = conversation_id or db.create_conversation(settings.db)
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
    memories = [memory["text"] for memory in db.list_memories(settings.db)]
    box = Toolbox(settings.db, messages)
    passages = box.passages
    tools_work = not use_files  # with the files switch on, the passages are already there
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
    steps: list[dict] = box.look_first() if tools_work else []
    taken = 0
    sources: list[dict] = []
    result: dict = {"done": True}
    try:
        while True:
            calls: list[dict] = []
            start = len(pieces)
            try:
                async with aclosing(
                    stream_reply(
                        messages,
                        settings,
                        llm_transport,
                        memories=memories,
                        file_names=box.file_names if tools_work else [],
                        tools=box.offered() if tools_work else [],
                        steps=steps,
                        last=taken == MAX_STEPS,
                    )
                ) as reply:
                    async for piece in reply:
                        if isinstance(piece, list):
                            calls = piece
                            continue
                        if pieces and len(pieces) == start:
                            piece = f"\n\n{piece}"  # text from before a tool call
                        pieces.append(piece)
                        yield event({"delta": piece})
            except ToolsRefused:
                if len(pieces) > start:
                    raise
                tools_work = False
                continue
            if not calls or taken == MAX_STEPS:
                break
            taken += 1
            steps.append({"role": "assistant", "content": None, "tool_calls": calls})
            for call in calls:
                known = len(box.remembered)
                answer = box.run(call["function"]["name"], call["function"]["arguments"])
                steps.append({"role": "tool", "tool_call_id": call["id"], "content": answer})
                for fact in box.remembered[known:]:
                    yield event({"remembered": fact})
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
def conversations(settings: Here) -> list[dict]:
    return db.list_conversations(settings.db)


@api.get("/conversations/{conversation_id}")
def conversation(conversation_id: int, settings: Here) -> list[dict]:
    path = settings.db
    if not db.conversation_exists(path, conversation_id):
        raise HTTPException(404, "Conversation not found")
    return db.list_messages(path, conversation_id)


@api.get("/documents")
def documents(settings: Here) -> list[dict]:
    return files.list_all(settings.db)


# The body is read here, not by FastAPI, so nothing is read before the login check.
@api.post("/documents", status_code=201)
async def add_document(request: Request, settings: Here) -> dict:
    if demo.on():
        raise HTTPException(403, "The demo has sample files only.")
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
        return await run_in_threadpool(files.add, settings.db, name, data)
    except files.FileProblem as problem:
        raise HTTPException(422, str(problem)) from None


@api.delete("/documents/{document_id}", status_code=204)
def remove_document(document_id: int, settings: Here) -> None:
    if not files.remove(settings.db, document_id):
        raise HTTPException(404, "File not found")


@api.get("/memories")
def memories(settings: Here) -> list[dict]:
    return db.list_memories(settings.db)


@api.delete("/memories/{memory_id}", status_code=204)
def remove_memory(memory_id: int, settings: Here) -> None:
    if not db.remove_memory(settings.db, memory_id):
        raise HTTPException(404, "Memory not found")


@api.post("/speech")
async def write_down(request: Request, settings: Here) -> dict[str, str]:
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in speech.KINDS:
        raise HTTPException(415, "Adda cannot use this kind of recording.")
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > speech.MAX_BYTES:
        raise HTTPException(413, "This recording is too long.")
    if problem := over_limit(request, "recording"):
        raise HTTPException(429, problem)
    try:
        text = await speech.write_down(
            await request.body(), kind, settings, llm_transport
        )
    except ProviderError as problem:
        raise HTTPException(502, str(problem)) from None
    if not text:
        raise HTTPException(422, "Adda did not hear any words. Try again.")
    return {"text": text}


app.include_router(auth.router)
app.include_router(api)

# Python programs run in this worker, in the browser. The browser lets it load Adda's own
# files and nothing else, so a program cannot send anything out.
WORKER_RULES = "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'"


class WebApp(StaticFiles):
    async def get_response(self, path: str, scope: dict) -> Response:
        response = await super().get_response(path, scope)
        if path == "python-worker.js":
            response.headers["Content-Security-Policy"] = WORKER_RULES
        return response


WEB = config.ROOT / "web" / "dist"
if WEB.is_dir():  # built by `npm run build` in web/
    app.mount("/", WebApp(directory=WEB, html=True))
