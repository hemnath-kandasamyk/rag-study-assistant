"""Document endpoints: upload, list and delete study files.

Flow for an upload (POST /api/documents):
  1. Validate type, size, emptiness and duplicates -> clear 4xx error messages.
  2. Save a row with status "Processing".
  3. Extract text, chunk, embed and store in ChromaDB (in a worker thread).
  4. On success: status "Ready".  On failure: status "Failed" + clear error message.
"""

import hashlib
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from .. import db
from ..config import get_settings
from ..deps import get_session_id
from ..rate_limit import check_rate_limit, client_ip
from ..schemas import DocumentOut
from ..services import ingest
from ..services.extract import LEGACY_EXTENSIONS, SUPPORTED_EXTENSIONS

router = APIRouter(prefix="/api/documents", tags=["documents"])

READ_CHUNK_BYTES = 1024 * 1024  # read uploads in 1 MB pieces so huge files cannot fill memory
MAX_FILE_NAME_CHARS = 180  # long names are shortened (the extension is kept) to fit the UI and metadata


def _document_out(document: dict) -> dict:
    """Pick the public fields of a document row."""
    return {
        "id": document["id"],
        "file_name": document["file_name"],
        "file_type": document["file_type"],
        "status": document["status"],
        "created_at": document["created_at"],
    }


def _clean_file_name(name: str | None) -> str:
    """
    Keep only the file name itself. Browsers normally send just the name, but some send a
    full path (with / or \\ on any operating system). Control characters and invisible
    direction marks are removed because they could break the UI or a citation label.
    """
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(ch for ch in base if ch.isprintable() and ch not in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069").strip()
    if len(base) > MAX_FILE_NAME_CHARS:
        stem, dot, extension = base.rpartition(".")
        if dot and len(extension) <= 10:
            keep = MAX_FILE_NAME_CHARS - len(extension) - 1
            base = stem[:keep].rstrip() + "." + extension
        else:
            base = base[:MAX_FILE_NAME_CHARS].rstrip()
    return base


def _too_large_detail(file_name: str, settings) -> str:
    shown = f"'{file_name}'" if file_name else "This file"
    return f"{shown} is too large. The maximum size is {settings.max_file_size_mb} MB."


async def _delete_everything(document: dict) -> None:
    """Remove a document's vectors, saved file and database row. Raises VectorStoreError if vectors stay."""
    await ingest.cleanup_document(document["session_id"], document["id"], document["file_type"])
    db.delete_document(document["id"])


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    session_id: str = Depends(get_session_id),
) -> dict:
    """Upload a PDF, PPTX, DOCX or TXT file (max 20 MB) and make it searchable."""
    settings = get_settings()
    check_rate_limit("upload-ip", client_ip(request), settings.upload_ip_rate_limit_per_minute)
    check_rate_limit("upload", session_id, settings.upload_rate_limit_per_minute)

    file_name = _clean_file_name(file.filename)
    if not file_name:
        raise HTTPException(
            status_code=400,
            detail="The file name is missing. Please choose the file again and upload it.",
        )
    extension = Path(file_name).suffix.lower()

    # FR-11: reject unsupported file types with a clear message
    if extension in LEGACY_EXTENSIONS:
        new_extension = LEGACY_EXTENSIONS[extension]
        raise HTTPException(
            status_code=400,
            detail=f"Old '{extension}' files are not supported. Open it in PowerPoint/Word and save it as '{'.' + new_extension}' first.",
        )
    if extension not in SUPPORTED_EXTENSIONS:
        shown = f"'{extension}'" if extension else "no file extension"
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type ({shown}). Please upload a PDF, PPTX, DOCX or TXT file.",
        )
    file_type = SUPPORTED_EXTENSIONS[extension]

    # Read the upload in pieces and stop as soon as it is larger than the limit (20 MB).
    # (Much larger requests are already rejected by the Content-Length guard in main.py.)
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    buffer = bytearray()
    try:
        while True:
            piece = await file.read(READ_CHUNK_BYTES)
            if not piece:
                break
            buffer.extend(piece)
            if len(buffer) > max_bytes:
                raise HTTPException(status_code=413, detail=_too_large_detail(file_name, settings))
    finally:
        await file.close()
    data = bytes(buffer)

    # FR-11: reject empty files
    if not data:
        raise HTTPException(
            status_code=400,
            detail=f"'{file_name}' is empty. Please choose a file that contains your notes.",
        )

    # FR-11: reject duplicates (same content already uploaded in this session)
    file_hash = hashlib.sha256(data).hexdigest()

    def duplicate_error(existing: dict) -> HTTPException:
        return HTTPException(
            status_code=409,
            detail=f"You already uploaded '{existing['file_name']}'. Delete it from your files first if you want to upload it again.",
        )

    existing = db.find_document_by_hash(session_id, file_hash)
    if existing is not None:
        if existing["status"] == "Failed":
            # The earlier attempt failed, so let the student try again: remove the old attempt first
            try:
                await _delete_everything(existing)
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Could not replace the earlier failed upload right now. Please try again.",
                ) from exc
        else:
            raise duplicate_error(existing)

    # Create the row as "Processing" (FR-9). A unique index on (session_id, file_hash)
    # makes sure two simultaneous uploads of the same file cannot both pass the check above
    # (for example when several server workers or browser tabs are involved).
    try:
        document = db.create_document(session_id, file_name, file_type, file_hash, status="Processing")
    except sqlite3.IntegrityError as exc:
        existing = db.find_document_by_hash(session_id, file_hash)
        if existing is not None:
            raise duplicate_error(existing) from exc
        raise
    doc_id = document["id"]

    try:
        # Keep a copy of the original file, then extract -> chunk -> embed -> store
        ingest.save_upload_file(session_id, doc_id, file_type, data)
        await ingest.process_document(
            data=data,
            file_type=file_type,
            session_id=session_id,
            doc_id=doc_id,
            file_name=file_name,
        )
    except ingest.IngestError as exc:
        failed = await _fail_upload(doc_id, session_id, file_type)
        if failed is None:
            raise HTTPException(status_code=404, detail="File not found.") from exc
        # The "document" field lets the frontend show the Failed row immediately
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "document": _document_out(failed)},
        ) from exc
    except Exception as exc:
        failed = await _fail_upload(doc_id, session_id, file_type)
        if failed is None:
            raise HTTPException(status_code=404, detail="File not found.") from exc
        raise HTTPException(
            status_code=500,
            detail={
                "message": f"Something went wrong while processing '{file_name}'. Please try again.",
                "document": _document_out(failed),
            },
        ) from exc

    # Success: the file is now searchable. If it was deleted from another tab while it was
    # processing, remove anything that was just stored instead of leaving orphan vectors.
    db.update_document_status(doc_id, "Ready")
    finished = db.get_document(doc_id)
    if finished is None:
        try:
            await ingest.cleanup_document(session_id, doc_id, file_type)
        except Exception:
            pass
        raise HTTPException(status_code=404, detail="The file was deleted before processing finished.")
    return _document_out(finished)


async def _fail_upload(doc_id: int, session_id: str, file_type: str) -> dict | None:
    """Mark an upload as Failed, remove anything partial, and return the row (None if deleted)."""
    db.update_document_status(doc_id, "Failed")
    try:
        await ingest.cleanup_document(session_id, doc_id, file_type)
    except Exception:
        pass  # cleanup is best-effort; the row stays "Failed" and can be deleted by the user
    return db.get_document(doc_id)


@router.get("", response_model=list[DocumentOut])
def list_documents(session_id: str = Depends(get_session_id)) -> list[dict]:
    """List this session's uploaded files with their status, newest first."""
    return [_document_out(document) for document in db.list_documents(session_id)]


@router.delete("/{doc_id}")
async def delete_document(doc_id: int, session_id: str = Depends(get_session_id)) -> dict:
    """Delete one uploaded file and all of its vectors from ChromaDB."""
    document = db.get_document(doc_id)
    # A file from another session is reported as "not found" (sessions are private)
    if document is None or document["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="File not found.")

    try:
        await _delete_everything(document)  # vectors first, then the row
    except Exception as exc:
        # If the vectors could not be removed, keep the row so the user can retry
        raise HTTPException(
            status_code=503,
            detail="Could not delete the file's vectors right now. Please try again.",
        ) from exc

    return {"deleted": doc_id}
