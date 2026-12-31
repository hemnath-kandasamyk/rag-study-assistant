"""FastAPI entry point for the RAG Study Assistant backend."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db
from .config import get_settings
from .routes import chat, documents
from .services import embeddings, ingest
from .services import llm as llm_service

logger = logging.getLogger("uvicorn.error")

# A multipart upload carries a little more than the file bytes (boundaries + headers)
MULTIPART_OVERHEAD_BYTES = 1024 * 1024


async def cleanup_stale_processing() -> None:
    """
    If the server stopped in the middle of processing a file, mark that row as Failed and
    remove the partial vectors / saved copy it left behind.
    """
    stale = db.list_processing_documents()
    if not stale:
        return
    db.fail_stale_processing_documents()
    for document in stale:
        try:
            await ingest.cleanup_document(document["session_id"], document["id"], document["file_type"])
        except Exception:
            logger.warning("Could not clean up interrupted upload %s", document["id"], exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run once when the server starts (and clean up on shutdown)."""
    db.init_db()  # Make sure the SQLite tables exist
    await cleanup_stale_processing()
    # Create the Groq clients now (a couple of seconds, no network call) so the first answer is fast
    await asyncio.to_thread(llm_service.warm_up_models)
    # Load the local embedding model now (about 25 s the first time in a run, no network call
    # once downloaded) so the first upload or question does not wait for it.
    try:
        await asyncio.to_thread(embeddings.warm_up)
    except embeddings.EmbeddingError as exc:
        # Do not stop the server: uploads/questions report this clearly when they need the model
        logger.warning("Embedding model could not be loaded at startup: %s", exc)
    yield


app = FastAPI(
    title="RAG Study Assistant API",
    description="Chat with an AI study assistant and get answers from your own notes, with citations.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow the React dev/preview server (Vite) to call this API from the browser
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)


@app.middleware("http")
async def reject_oversized_uploads(request: Request, call_next):
    """
    Stop a huge upload before it is read: a request whose Content-Length is already far
    above the 20 MB file limit is answered with 413 straight away. The per-file limit in
    the upload route still checks the exact size of the file itself.
    """
    if request.method == "POST" and request.url.path.rstrip("/") == "/api/documents":
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            current = get_settings()
            limit = current.max_file_size_mb * 1024 * 1024
            if int(content_length) > limit + MULTIPART_OVERHEAD_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": (
                            "The file is too large. "
                            f"The maximum size is {current.max_file_size_mb} MB."
                        )
                    },
                )
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Small, safe headers that every browser response should carry."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Keep error bodies in the API's simple {"detail": "clear message"} shape instead of
    FastAPI's raw validation list, so every client shows a readable message.
    """
    message = "Invalid request. Check the values you sent and try again."
    for error in exc.errors():
        location = error.get("loc") or ()
        if "message" in location:
            message = "Message must be between 1 and 4000 characters and must not be blank."
            break
        if "file" in location:
            message = "No file was received. Please choose a file and try again."
            break
    return JSONResponse(status_code=422, content={"detail": message})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Hide technical details from students, log them for the developer, and always answer JSON."""
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on the server. Please try again."},
    )


# API routes
app.include_router(chat.router)
app.include_router(documents.router)


@app.get("/", tags=["health"])
def root() -> dict:
    """Small welcome response so you can check the server is running."""
    return {"name": "RAG Study Assistant API", "docs": "/docs", "health": "/api/health"}


@app.get("/api/health", tags=["health"])
def health() -> dict:
    """Health check used to confirm the backend is up."""
    return {"status": "ok"}
