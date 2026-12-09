"""FastAPI routes and a Fetch-compatible Server-Sent Events stream."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import json
import logging
from typing import Annotated

from fastapi import FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints
from starlette.exceptions import HTTPException

from app.config import ROOT, Settings
from app.runtime import ResearchRuntime

LOGGER = logging.getLogger(__name__)
STATIC = ROOT / "app/static"
THREAD_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$"
ThreadId = Annotated[str, StringConstraints(pattern=THREAD_PATTERN)]
ThreadPath = Annotated[str, Path(pattern=THREAD_PATTERN)]

INTERNAL_ERROR = {"code": "internal_error", "message": "Something went wrong while saving or running this research. Please try again."}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thread_id: ThreadId
    message: Annotated[str, StringConstraints(max_length=2000)]


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def error_payload(error: dict) -> dict:
    return {"answer": error["message"], "sources": [], "topic": "", "trace": [], "warnings": [], "error": error}


def pack_sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        with ResearchRuntime(settings) as runtime, ThreadPoolExecutor(max_workers=4) as workers:
            application.state.runtime = runtime
            application.state.workers = workers
            yield

    application = FastAPI(title="Research Assistant Agent", version="1.0.0", lifespan=lifespan)
    application.mount("/static", StaticFiles(directory=STATIC), name="static")

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError):
        return JSONResponse(error_payload({
            "code": "validation_error",
            "message": "Check the request fields. Thread IDs may contain letters, numbers, dashes and underscores.",
        }), status_code=422)

    @application.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        message = {404: "The requested item could not be found.", 405: "That method is unavailable for this endpoint."}
        return JSONResponse(
            error_payload({"code": f"http_{exc.status_code}", "message": message.get(exc.status_code, "The request could not be completed.")}),
            status_code=exc.status_code, headers=exc.headers,
        )

    @application.exception_handler(Exception)
    async def unexpected_error(_request: Request, exc: Exception):
        LOGGER.error("Research request failed", exc_info=exc)
        return JSONResponse(error_payload(INTERNAL_ERROR), status_code=503)

    @application.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    @application.post("/api/chat")
    def chat(body: ChatRequest, request: Request):
        return request.app.state.runtime.turn(body.thread_id, body.message)

    @application.post("/api/chat/stream")
    async def stream(body: ChatRequest, request: Request):
        runtime = request.app.state.runtime
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        closed = asyncio.Event()

        def publish(event: dict):
            if not loop.is_closed():
                loop.call_soon_threadsafe(lambda: None if closed.is_set() else queue.put_nowait(event))

        def run():
            try:
                runtime.turn(body.thread_id, body.message, publish)
            except Exception:
                LOGGER.exception("Research stream failed")
                publish({"type": "done", **error_payload(INTERNAL_ERROR)})

        async def generate():
            loop.run_in_executor(request.app.state.workers, run)
            try:
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), 12)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield pack_sse(event)
                    if event["type"] == "done":
                        break
            finally:
                # A disconnected client can reconnect to the completed, checkpointed turn.
                closed.set()

        return StreamingResponse(generate(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
        })

    @application.get("/api/history/{thread_id}")
    def history(thread_id: ThreadPath, request: Request):
        return request.app.state.runtime.history(thread_id)

    @application.get("/api/threads")
    def threads(request: Request):
        return {"threads": request.app.state.runtime.threads()}

    @application.patch("/api/threads/{thread_id}")
    def rename(thread_id: ThreadPath, body: RenameRequest, request: Request):
        if not request.app.state.runtime.rename(thread_id, body.title):
            raise HTTPException(status_code=404)
        return {"id": thread_id, "title": body.title}

    @application.delete("/api/threads/{thread_id}")
    def delete(thread_id: ThreadPath, request: Request):
        request.app.state.runtime.delete(thread_id)
        return {"deleted": thread_id}

    @application.get("/api/graph")
    def graph(request: Request):
        return {"mermaid": request.app.state.runtime.graph.get_graph().draw_mermaid()}

    @application.get("/api/health")
    def health():
        return {"status": "ok", "mode": settings.mode, "search": "tavily" if settings.tavily_key else "mock"}

    return application


app = create_app()
