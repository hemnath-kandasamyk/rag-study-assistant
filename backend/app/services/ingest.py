"""Document ingestion: extract text -> chunk -> embed -> store in ChromaDB."""

import asyncio
from pathlib import Path

from ..config import get_settings
from . import embeddings, extract, vectorstore
from .chunk import chunk_pages


class IngestError(Exception):
    """Raised when a valid file cannot be processed (message is safe to show to the user)."""


def upload_path(session_id: str, doc_id: int, file_type: str) -> Path:
    """Where the original copy of an uploaded file is kept."""
    return get_settings().uploads_dir / session_id / f"{doc_id}.{file_type}"


def save_upload_file(session_id: str, doc_id: int, file_type: str, data: bytes) -> None:
    """Save the original uploaded file on disk."""
    path = upload_path(session_id, doc_id, file_type)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def remove_saved_file(session_id: str, doc_id: int, file_type: str) -> None:
    """Delete the saved copy of an uploaded file (missing files are ignored)."""
    path = upload_path(session_id, doc_id, file_type)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _process_in_thread(data: bytes, file_type: str, session_id: str, doc_id: int, file_name: str) -> int:
    """The slow part (extract, chunk, embed, store). Runs in a worker thread. Returns chunk count."""
    # 1. Extract text page by page
    try:
        pages = extract.extract_pages(file_type, data)
    except extract.ExtractionError as exc:
        raise IngestError(str(exc)) from exc

    # 2. Split into overlapping chunks (never crossing a page or slide)
    chunks = chunk_pages(pages)
    if not chunks:
        raise IngestError("No readable text was found in this file.")

    # 3. Turn each chunk into a vector with all-MiniLM-L6-v2
    try:
        vectors = embeddings.embed_texts([chunk.text for chunk in chunks])
    except embeddings.EmbeddingError as exc:
        raise IngestError(str(exc)) from exc

    # 4. Store vectors + metadata in ChromaDB
    try:
        vectorstore.add_chunks(
            session_id=session_id,
            doc_id=doc_id,
            file_name=file_name,
            file_type=file_type,
            chunks=chunks,
            embeddings=vectors,
        )
    except vectorstore.VectorStoreError as exc:
        raise IngestError(str(exc)) from exc

    return len(chunks)


async def process_document(data: bytes, file_type: str, session_id: str, doc_id: int, file_name: str) -> int:
    """Run the ingestion pipeline without blocking the API server."""
    return await asyncio.to_thread(_process_in_thread, data, file_type, session_id, doc_id, file_name)


async def cleanup_document(session_id: str, doc_id: int, file_type: str) -> None:
    """Delete a document's vectors and its saved file. Raises VectorStoreError if vectors remain."""
    await asyncio.to_thread(vectorstore.delete_document, doc_id)
    remove_saved_file(session_id, doc_id, file_type)
