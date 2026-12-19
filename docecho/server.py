import asyncio
import logging
import os
import stat
import time
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from .agent import DURATION, ask, try_lookup
from . import accounts
from .files import MAX_BYTES, extract
from .library import Library
from .models import LocalModels, ModelError
from .speech import MAX_AUDIO, synthesize, transcribe

BASE = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
DEFAULT_DATA = BASE / "DocEcho" / "data"
LEGACY_DATA = BASE / "DocuMind" / "data"
if not DEFAULT_DATA.exists() and (LEGACY_DATA / "library.sqlite").is_file():
    DEFAULT_DATA = LEGACY_DATA
ROOT = Path(os.environ.get("DOCECHO_DATA", DEFAULT_DATA))
PARALLEL = max(1, min(int(os.environ.get("DOCECHO_PARALLEL", 1)), 4))


class Credentials(BaseModel):
    name: str = Field(max_length=40)
    password: SecretStr = Field(max_length=256)
    setup: SecretStr | None = Field(default=None, max_length=64)


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class ModelSelection(BaseModel):
    model: str = Field(min_length=1, max_length=300)
    context: Literal[4096, 8192, 16384, 32768] = 4096


class Question(ModelSelection):
    question: str = Field(min_length=1, max_length=5000)
    mode: Literal["Search", "Chat"] = "Chat"
    model: str = Field(default="", max_length=300)
    embed: str = Field(default="", max_length=300)


class IndexRequest(BaseModel):
    embed: str = Field(min_length=1, max_length=300)


def make_app(root=ROOT, client=None):
    @asynccontextmanager
    async def lifespan(app):
        nonlocal lib
        runtime = client or LocalModels(PARALLEL)
        accounts.initialize(root)
        lib = Library(root, runtime)
        try:
            yield
        finally:
            await asyncio.gather(*(job["task"] for job in indexing.values()), return_exceptions=True)
            lib.vectors.close()
            if not client:
                runtime.client.close()

    def authorize(request: Request):
        if request.scope["endpoint"] is login:
            return
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        owner = accounts.identity(root, token) if token else None
        if not owner:
            raise HTTPException(401, "Sign in to DocEcho.")
        request.state.owner = owner
        request.state.token = token
        chat = request.path_params.get("chat")
        if chat and not lib.owns(owner, chat):
            raise HTTPException(404, "Chat not found.")

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                  dependencies=[Depends(authorize)])
    lib = None
    active = set()
    jobs = {}
    indexing = {}
    index_slot = asyncio.Semaphore(1)
    compute = asyncio.Semaphore(PARALLEL + 1)
    ingestion = asyncio.Semaphore(1)  # PDFium is not thread safe.
    sign_in = asyncio.Semaphore(1)
    speaker = asyncio.Lock()
    transcription = asyncio.Lock()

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
                                       "media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer"})
        return response

    @asynccontextmanager
    async def reserve(chat, question=None):
        if chat in active:
            raise HTTPException(409, "This chat is busy. Wait for its current request.")
        if chat not in indexing and len(active | indexing.keys()) >= 12:
            raise HTTPException(429, "The local queue is full. Try again shortly.")
        active.add(chat)
        try:
            job = None
            if question is not None:
                job = jobs[chat] = {"question":question, "label":"Waiting in queue",
                                    "started":time.monotonic()}
            if chat in indexing:
                # Join the existing build. Never race a file replacement or delete.
                await asyncio.shield(indexing[chat]["task"])
            yield job
        except KeyError as exc:
            raise HTTPException(404, "Chat or file no longer exists.") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except ModelError as exc:
            raise HTTPException(503, str(exc)) from exc
        finally:
            jobs.pop(chat, None)
            active.remove(chat)

    @app.post("/api/login")
    async def login(body: Credentials):
        async with sign_in:
            try:
                if body.setup is not None:
                    if body.name != "owner":
                        raise HTTPException(400, "First-time setup is for owner only.")
                    token = await run_in_threadpool(accounts.setup_owner, root, body.setup.get_secret_value(),
                                                    body.password.get_secret_value())
                    if not token:
                        raise HTTPException(401, "Setup link expired or already used. Reopen Start DocEcho.cmd.")
                else:
                    token = await run_in_threadpool(accounts.login, root, body.name, body.password.get_secret_value())
            except ValueError as exc:
                raise HTTPException(401, str(exc)) from None
        if not token:
            raise HTTPException(401, "Sign-in failed. After five attempts, wait one minute.")
        return {"token":token, "name":body.name.strip().lower(), "expiresIn":accounts.SESSION_SECONDS}

    @app.post("/api/logout")
    def logout(request: Request):
        accounts.logout(root, request.state.token)
        return {"ok":True}

    @app.post("/api/speech")
    async def speech(body: Speech):
        if speaker.locked():
            raise HTTPException(429, "Local speech is busy. Try again shortly.")
        async with speaker:
            try:
                audio = await run_in_threadpool(synthesize, body.text)
            except OSError:
                raise HTTPException(503, "No local speech voice is available.") from None
        return Response(audio, media_type="audio/wav")

    @app.post("/api/transcribe")
    async def dictation(request: Request):
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "Expected 16 kHz mono PCM audio.")
        pcm = bytearray()
        async for part in request.stream():
            if len(pcm) + len(part) > MAX_AUDIO:
                raise HTTPException(413, "Dictation is limited to 30 seconds.")
            pcm.extend(part)
        if transcription.locked():
            raise HTTPException(429, "Dictation is busy. Please try again in a moment.")
        async with transcription:
            try:
                return {"text": await run_in_threadpool(transcribe, pcm)}
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            except OSError as exc:
                raise HTTPException(503, str(exc)) from None

    @app.get("/api/models")
    def models():
        return lib.models.discover()

    @app.post("/api/models/preload")
    async def preload(body: ModelSelection):
        if active or indexing:
            return {"loaded":False}
        try:
            return {"loaded":await run_in_threadpool(lib.models.preload, body.model, body.context)}
        except ModelError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.get("/api/chats")
    def chats(request: Request):
        return lib.list_chats(request.state.owner)

    @app.post("/api/chats")
    def new_chat(request: Request):
        return lib.read(lib.create(request.state.owner))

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

    def import_file(chat, name, data, ocr, policy=False):
        lib.read(chat)
        digest = sha256(data + bytes([ocr and name.lower().endswith(".pdf")])).hexdigest()
        if lib.has(chat, digest):
            raise HTTPException(409, "This file is already in the chat.")
        try:
            tables = []
            pages = lib.policy_pages(digest) if policy else None
            if pages is None:
                pages = extract(name, bytes(data), ocr, tables)
        except UnicodeError as exc:
            raise HTTPException(400, "Save the text as UTF-8 and try again.") from exc
        except ValueError:
            raise
        except Exception as exc:
            logging.warning("File extraction failed (%s)", type(exc).__name__)
            raise HTTPException(400, "Could not read the file. Check its format or password protection.") from exc
        lib.add(chat, name, digest, pages, tables, policy=policy)
        return lib.read(chat)

    def policy_files():
        folder = root / "policies"
        def linked(path):
            return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                             & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        try:
            if linked(folder) or not folder.is_dir():
                return {}
            return {p.name: p for p in folder.iterdir() if p.suffix.lower() == ".pdf"
                    and not linked(p) and p.is_file() and not p.name.startswith(".")}
        except OSError:
            return {}

    @app.get("/api/policies")
    def policies():
        return sorted(policy_files(), key=str.casefold)

    @app.post("/api/chats/{chat}/policies")
    async def attach_policy(chat: str, name: str):
        def attach():
            path = policy_files().get(name)
            if path is None:
                raise HTTPException(404, "Policy unavailable. Refresh the policy list.")
            try:
                with path.open("rb") as pdf:
                    data = pdf.read(MAX_BYTES + 1)
            except OSError:
                raise HTTPException(404, "Policy unavailable.") from None
            if len(data) > MAX_BYTES:
                raise HTTPException(413, "Files must be 25 MB or smaller.")
            return import_file(chat, name, data, False, policy=True)

        async with reserve(chat), ingestion:
            return await run_in_threadpool(attach)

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

            return await run_in_threadpool(import_file, chat, name, data, ocr)


    async def build_index(chat, model, job):
        def process():
            lib.models.check(model)
            lib.index(chat, model, lambda label: job.update(label=label))
        try:
            async with index_slot, compute:
                await run_in_threadpool(process)
        except Exception as exc:
            # Keep keyword search available. The next question can retry indexing.
            logging.warning("Background indexing failed (%s)", type(exc).__name__)
        finally:
            indexing.pop(chat, None)

    @app.post("/api/chats/{chat}/index", status_code=202)
    async def start_index(chat: str, body: IndexRequest):
        if chat in indexing:
            if indexing[chat]["model"] != body.embed:
                raise HTTPException(409, "Another embedding model is indexing this chat.")
            return {"started":False}
        async with reserve(chat):
            current = await run_in_threadpool(lib.read, chat)
            if all(doc["model"] == body.embed for doc in current["docs"]):
                return {"started":False}
            job = indexing[chat] = {"model":body.embed, "label":"Preparing search index",
                                    "started":time.monotonic()}
            job["task"] = asyncio.create_task(build_index(chat, body.embed, job))
            return {"started":True}

    @app.get("/api/chats/{chat}/progress")
    async def progress(chat: str):
        job = jobs.get(chat)
        index = indexing.get(chat)
        if not job and not index:
            return None
        return {"question": job["question"] if job else "", "label": (index or job)["label"],
                "kind": "question" if job else "index",
                "elapsed": int(time.monotonic() - (job or index)["started"])}

    @app.post("/api/chats/{chat}/ask")
    async def question(chat: str, body: Question):
        query = body.question.strip()
        if not query:
            raise HTTPException(400, "Enter a question.")
        async with reserve(chat, query) as job:
            def update(label):
                job["label"] = label

            def process():
                ask(lib, lib.read(chat), query, body.mode, body.model, body.embed, body.context, update)
                return lib.read(chat)
            if body.mode == "Chat" and DURATION.fullmatch(query):
                update("Checking for an exact policy quote")
                result = await run_in_threadpool(try_lookup, lib, chat, query)
                if result:
                    return result
                update("Waiting in queue")
            async with compute:
                return await run_in_threadpool(process)

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app


app = make_app()
