"""Local web server: a small JSON interface plus one static page. It listens on this computer only."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from urllib.parse import unquote

import pymupdf
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, monitor
from .config import Settings, load_settings
from .errors import AssistantError, DocumentError, NotReady
from .generation.answer import answer
from .ingestion.extract import open_document
from .ingestion.pipeline import build_or_load
from .ollama import Ollama
from .retrieval.index import Index

UI = Path(__file__).parent / "ui"
MAX_UPLOAD = 60 * 1024 * 1024


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class Assistant:
    """Everything the server keeps in memory. One question is answered at a time, to stay inside 8 GB."""

    def __init__(self, settings: Settings, ollama: Ollama | None = None):
        self.settings = settings
        self.ollama = ollama or Ollama(settings)
        self.index: Index | None = None
        self.path = settings.document_path
        self.model: dict | None = None
        self.state = {"stage": "Starting", "done": 0, "total": 1, "ready": False, "reused": False, "error": None}
        self.answering = threading.Lock()
        self.preparing = threading.Lock()

    def _report(self, stage: str, done: int, total: int) -> None:
        self.state.update(stage=stage, done=done, total=total)

    def prepare(self, path: Path | None = None, rebuild: bool = False) -> None:
        """Check the model, then load or build the index. Problems become messages, not crashes."""
        with self.preparing:
            self.state.update(ready=False, error=None, stage="Checking the local model", done=0, total=1)
            try:
                self.ollama.version()
                self.model = self.ollama.check_language_model(self.settings.llm_model)
                target = path or self.path
                index, reused = build_or_load(self.settings, self.ollama, self._report, target, rebuild)
                self.index, self.path = index, target
                self.state.update(ready=True, reused=reused, stage="Ready", done=1, total=1)
            except AssistantError as error:
                self.state.update(error={"code": error.code, "message": str(error)}, stage="Needs attention")
            except Exception as error:                        # last resort: show it, keep the server alive
                self.state.update(error={"code": "unexpected", "message": f"Unexpected problem: {error}"},
                                  stage="Needs attention")

    def prepare_in_background(self, **kwargs) -> None:
        threading.Thread(target=self.prepare, kwargs=kwargs, daemon=True).start()


def create_app(settings: Settings | None = None, ollama: Ollama | None = None, autostart: bool = True) -> FastAPI:
    settings = settings or load_settings()
    assistant = Assistant(settings, ollama)
    app = FastAPI(title="Pramaan", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.assistant = assistant
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"])
    if autostart:
        assistant.prepare_in_background()

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        # The page may load nothing from the internet: no fonts, scripts, images or analytics.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AssistantError)
    async def known(_request: Request, error: AssistantError):
        return JSONResponse({"error": {"code": error.code, "message": str(error)}}, status_code=409)

    @app.get("/api/status")
    def status():
        index = assistant.index
        metadata = settings.root / "data" / "document_metadata.json"
        about = json.loads(metadata.read_text(encoding="utf-8")) if metadata.exists() else {}
        if index and about.get("sha256") != index.manifest["sha256"]:
            about = {}
        return {"version": __version__, "state": assistant.state,
                "document": {**index.manifest, "title": about.get("title"), "issuer": about.get("issuer"),
                             "source_url": about.get("source_url")} if index else {"document": assistant.path.name},
                "model": assistant.model or {"model": settings.llm_model},
                "embed_model": settings.embed_model,
                "retrieval": {"mode": settings.retrieval, "top_k": settings.top_k,
                              "threshold": settings.min_similarity},
                "memory": monitor.snapshot(), "system": monitor.system()}

    @app.post("/api/ask")
    def ask(body: Question):
        index = assistant.index
        if not index or not assistant.state["ready"]:
            raise NotReady("The document is still being prepared. Please wait until the status shows Ready.")

        def events():
            with assistant.answering:
                try:
                    for event in answer(body.question, index, assistant.ollama, settings):
                        yield json.dumps(event, ensure_ascii=False) + "\n"
                except AssistantError as error:
                    yield json.dumps({"type": "error", "code": error.code, "message": str(error)}) + "\n"

        return StreamingResponse(events(), media_type="application/x-ndjson")

    @app.get("/api/page/{number}.png")
    def page_image(number: int, chunk: str | None = None, lines: str = Query("", pattern=r"^[\d,]*$"),
                   zoom: float = Query(1.6, ge=0.5, le=3)):
        """The real page from the PDF, with the passage outlined and the evidence highlighted."""
        with open_document(assistant.path) as document:
            if not 1 <= number <= document.page_count:
                raise DocumentError(f"Page {number} does not exist in this document.")
            page = document[number - 1]
            passage = assistant.index.by_id.get(chunk) if assistant.index and chunk else None
            if passage and passage.page == number:
                chosen = {int(i) for i in lines.split(",") if i}
                under, frame = page.new_shape(), page.new_shape()
                for i, (_text, x0, y0, x1, y1) in enumerate(passage.lines):
                    if i in chosen:
                        middle, half = (y0 + y1) / 2, min(y1 - y0, 14) / 2      # some fonts report very tall lines
                        under.draw_rect(pymupdf.Rect(x0 - 2, middle - half, x1 + 2, middle + half))
                        under.finish(color=None, fill=(1, 0.87, 0.35))
                under.commit(overlay=False)                                       # behind the text, so it stays readable
                xs0, ys0, xs1, ys1 = zip(*(line[1:] for line in passage.lines))
                frame.draw_rect(pymupdf.Rect(min(xs0) - 6, min(ys0) - 4, max(xs1) + 6, max(ys1) + 4))
                frame.finish(color=(0.09, 0.27, 0.23), width=1.2, fill=None)
                frame.commit()
            image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
        return Response(image, media_type="image/png")

    @app.post("/api/document")
    async def replace_document(request: Request):
        """Use another PDF. The body is the file itself; its name comes in the X-Filename header."""
        name = Path(unquote(request.headers.get("x-filename", "document.pdf"))).name
        name = re.sub(r"[^\w .()-]", "_", name).strip(" .")
        if not name.lower().endswith(".pdf"):
            raise DocumentError("Please choose a PDF file.")
        data = bytearray()
        async for part in request.stream():
            data += part
            if len(data) > MAX_UPLOAD:
                raise DocumentError("This file is larger than 60 MB.")
        folder = settings.root / "data" / "documents" / "added"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        target.write_bytes(data)
        try:
            open_document(target).close()
        except DocumentError:
            target.unlink(missing_ok=True)
            raise
        assistant.prepare_in_background(path=target)
        return {"accepted": name}

    @app.post("/api/retry")
    def retry():
        assistant.prepare_in_background()
        return {"started": True}

    @app.get("/api/benchmark")
    def benchmark():
        summary = settings.root / "evaluation" / "summary.json"
        if not summary.exists():
            return {"available": False}
        return {"available": True, **json.loads(summary.read_text(encoding="utf-8"))}

    app.mount("/", StaticFiles(directory=UI, html=True), name="ui")
    return app
