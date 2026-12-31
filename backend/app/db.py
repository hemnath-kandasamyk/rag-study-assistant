"""SQLite helpers: connection handling, table creation, documents and chat messages."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from .config import get_settings


def _now() -> str:
    """Current UTC time as an ISO string (easy to read and sort)."""
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    """Open a new SQLite connection with rows returned as dictionaries."""
    db_file = get_settings().database_file
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_file, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Give a connection, commit on success, roll back on error, and always close."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the tables if they do not exist yet (safe to call on every start)."""
    with get_db() as conn:
        # WAL lets reads and writes from different requests run without blocking each other
        conn.execute("PRAGMA journal_mode=WAL")
        # Uploaded file metadata (one row per document, per session)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Processing',
                created_at TEXT NOT NULL
            )
            """
        )
        # Chat messages; sources is a JSON string like [{"file_name": ..., ...}]
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                sources TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            )
            """
        )
        # Indexes make "all rows for this session" fast
        conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_session ON documents(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)")
        # One copy of a file per session (blocks two simultaneous duplicate uploads).
        # Very old databases may already contain duplicates, in which case the index is skipped.
        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_session_hash ON documents(session_id, file_hash)"
            )
        except sqlite3.IntegrityError:
            pass


# ---------------------------------------------------------------------------
# Document helpers
# ---------------------------------------------------------------------------

def _row_to_document(row: sqlite3.Row) -> dict:
    """Convert a database row into a plain dict."""
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "file_name": row["file_name"],
        "file_type": row["file_type"],
        "file_hash": row["file_hash"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def create_document(session_id: str, file_name: str, file_type: str, file_hash: str, status: str = "Processing") -> dict:
    """Insert a new document row (status is usually 'Processing') and return it."""
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO documents (session_id, file_name, file_type, file_hash, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, file_name, file_type, file_hash, status, _now()),
        )
        doc_id = int(cursor.lastrowid)
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return _row_to_document(row)


def get_document(doc_id: int) -> dict | None:
    """Return one document by id, or None if it does not exist."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return _row_to_document(row) if row else None


def list_documents(session_id: str) -> list[dict]:
    """Return all documents of a session, newest first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM documents WHERE session_id = ? ORDER BY id DESC",
            (session_id,),
        ).fetchall()
    return [_row_to_document(row) for row in rows]


def find_document_by_hash(session_id: str, file_hash: str) -> dict | None:
    """Find a document of this session with the same file content (duplicate check)."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE session_id = ? AND file_hash = ? ORDER BY id DESC LIMIT 1",
            (session_id, file_hash),
        ).fetchone()
    return _row_to_document(row) if row else None


def update_document_status(doc_id: int, status: str) -> None:
    """Change a document's status ('Processing', 'Ready' or 'Failed')."""
    with get_db() as conn:
        conn.execute("UPDATE documents SET status = ? WHERE id = ?", (status, doc_id))


def delete_document(doc_id: int) -> bool:
    """Delete a document row; returns True if a row was removed."""
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return cursor.rowcount > 0


def count_documents(session_id: str, status: str | None = None) -> int:
    """Count documents of a session, optionally only those with a given status."""
    with get_db() as conn:
        if status is None:
            row = conn.execute("SELECT COUNT(*) AS n FROM documents WHERE session_id = ?", (session_id,)).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM documents WHERE session_id = ? AND status = ?",
                (session_id, status),
            ).fetchone()
    return int(row["n"])


def list_processing_documents() -> list[dict]:
    """Return every document still in the 'Processing' status."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM documents WHERE status = 'Processing' ORDER BY id ASC").fetchall()
    return [_row_to_document(row) for row in rows]


def fail_stale_processing_documents() -> int:
    """
    Called once at server startup: any row still 'Processing' was interrupted by a restart,
    so mark it 'Failed' instead of leaving it stuck forever.
    """
    with get_db() as conn:
        cursor = conn.execute("UPDATE documents SET status = 'Failed' WHERE status = 'Processing'")
        return cursor.rowcount


# ---------------------------------------------------------------------------
# Chat message helpers
# ---------------------------------------------------------------------------

def add_message(session_id: str, role: str, content: str, sources: list[dict] | None = None) -> int:
    """Insert one chat message and return its new id."""
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO messages (session_id, role, content, sources, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, json.dumps(sources or []), _now()),
        )
        return int(cursor.lastrowid)


def add_exchange(session_id: str, question: str, answer: str, sources: list[dict] | None = None) -> None:
    """
    Save one complete question + answer pair in a single transaction.
    Either both rows are written or neither is, so history never holds half an exchange
    (a question whose answer failed, was stopped or was cut off by a disconnect).
    """
    now = _now()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, sources, created_at) VALUES (?, 'user', ?, '[]', ?)",
            (session_id, question, now),
        )
        conn.execute(
            "INSERT INTO messages (session_id, role, content, sources, created_at) VALUES (?, 'assistant', ?, ?, ?)",
            (session_id, answer, json.dumps(sources or [], ensure_ascii=False), now),
        )


def _row_to_message(row: sqlite3.Row) -> dict:
    """Convert a database row into a plain dict, parsing the sources JSON."""
    try:
        sources = json.loads(row["sources"]) if row["sources"] else []
    except json.JSONDecodeError:
        sources = []
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "sources": sources,
        "created_at": row["created_at"],
    }


def get_messages(session_id: str) -> list[dict]:
    """Return every message of a session, oldest first (used by the history endpoint)."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    return [_row_to_message(row) for row in rows]


def get_recent_messages(session_id: str, limit: int) -> list[dict]:
    """Return the last `limit` messages of a session, oldest first (used as LLM context)."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM (SELECT * FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (session_id, limit),
        ).fetchall()
    return [_row_to_message(row) for row in rows]


def clear_messages(session_id: str) -> int:
    """Delete all messages of a session and return how many were removed."""
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        return cursor.rowcount
