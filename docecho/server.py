import asyncio
import logging
import os
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .agent import ask
from .files import MAX_BYTES, extract
from .library import Library
from .models import LocalModels, ModelError

BASE = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
DEFAULT_DATA = BASE / "DocEcho" / "data"
LEGACY_DATA = BASE / "DocuMind" / "data"
if not DEFAULT_DATA.exists() and (LEGACY_DATA / "library.sqlite").is_file():
    DEFAULT_DATA = LEGACY_DATA
ROOT = Path(os.environ.get("DOCECHO_DATA", DEFAULT_DATA))
PARALLEL = max(1, min(int(os.environ.get("DOCECHO_PARALLEL", 1)), 4))


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    mode: Literal["Search", "Chat"] = "Chat"
    model: str = Field(default="", max_length=300)
    embed: str = Field(default="", max_length=300)
    context: Literal[4096, 8192, 16384, 32768] = 4096


def make_app(root=ROOT, client=None):
    @asynccontextmanager
    async def lifespan(app):
        nonlocal lib
        runtime = client or LocalModels(PARALLEL)
        lib = Library(root, runtime)
        try:
            yield
        finally:
            lib.vectors.close()
            if not client:
                runtime.client.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    lib = None
    active = set()
    compute = asyncio.Semaphore(PARALLEL + 1)
    ingestion = asyncio.Semaphore(1)  # PDFium is not thread safe.

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host", "")
        if host.split(":")[0] not in ("localhost", "127.0.0.1") or (
            request.headers.get("origin") not in (None, "http://" + host)
            or request.headers.get("sec-fetch-site") == "cross-site"
            or (request.url.path.startswith("/api/") and request.headers.get("x-docecho") != "local")
        ):
            return JSONResponse({"detail": "Local requests only."}, 403)
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
                                       "object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer"})
        return response

    @asynccontextmanager
    async def reserve(chat):
        if chat in active:
            raise HTTPException(409, "This chat is busy. Wait for its current request.")
        if len(active) >= 12:
            raise HTTPException(429, "The local queue is full. Try again shortly.")
        active.add(chat)
        try:
            yield
        except KeyError as exc:
            raise HTTPException(404, "Chat or file no longer exists.") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except ModelError as exc:
            raise HTTPException(503, str(exc)) from exc
        finally:
            active.remove(chat)

    @app.get("/api/models")
    def models():
        return lib.models.discover()

    @app.get("/api/chats")
    def chats():
        return lib.list_chats()

    @app.post("/api/chats")
    def new_chat():
        return lib.read(lib.create())

    @app.get("/api/chats/{chat}")
    def read(chat: str):
        try:
            return lib.read(chat)
        except KeyError:
            raise HTTPException(404, "Chat no longer exists.")

    @app.delete("/api/chats/{chat}")
    async def remove(chat: str, doc: str | None = None):
        async with reserve(chat):
            await run_in_threadpool(lib.remove, chat, doc)
        return {"ok": True}

    @app.post("/api/chats/{chat}/files")
    async def upload(chat: str, request: Request, name: str, ocr: bool = False):
        if not 0 < len(name) <= 250 or "/" in name or "\\" in name:
            raise HTTPException(400, "Invalid filename.")
        async with reserve(chat), ingestion:
            data = bytearray()
            async for block in request.stream():
                if len(data) + len(block) > MAX_BYTES:
                    raise HTTPException(413, "Files must be 25 MB or smaller.")
                data.extend(block)

            def process():
                lib.read(chat)
                digest = sha256(data + bytes([ocr and name.lower().endswith(".pdf")])).hexdigest()
                if lib.has(chat, digest):
                    raise HTTPException(409, "This file is already in the chat.")
                try:
                    pages = extract(name, bytes(data), ocr)
                except UnicodeError as exc:
                    raise HTTPException(400, "Save the text as UTF-8 and try again.") from exc
                except ValueError:
                    raise
                except Exception as exc:
                    logging.warning("File extraction failed (%s)", type(exc).__name__)
                    raise HTTPException(400, "Could not read the file. Check its format or password protection.") from exc
                lib.add(chat, name, digest, pages)
                return lib.read(chat)

            return await run_in_threadpool(process)

    @app.post("/api/chats/{chat}/ask")
    async def question(chat: str, body: Question):
        async with reserve(chat), compute:
            def process():
                if not body.question.strip():
                    raise ValueError("Enter a question.")
                ask(lib, lib.read(chat), body.question.strip(), body.mode, body.model, body.embed, body.context)
                return lib.read(chat)
            return await run_in_threadpool(process)

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app


app = make_app()
