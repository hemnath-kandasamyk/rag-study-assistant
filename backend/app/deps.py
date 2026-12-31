"""Shared FastAPI dependencies."""

import re

from fastapi import Header, HTTPException

# The session id is created by the browser, so only allow safe characters.
# This also protects file paths built from the session id (no "/" or "..").
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def get_session_id(x_session_id: str | None = Header(default=None, alias="X-Session-Id")) -> str:
    """
    Read and validate the X-Session-Id header.

    The browser creates a random session id and sends it with every request.
    It separates each visitor's files and chats (no login needed).
    """
    session_id = (x_session_id or "").strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="Missing X-Session-Id header.")
    if not SESSION_ID_PATTERN.match(session_id):
        raise HTTPException(
            status_code=400,
            detail="X-Session-Id must be 1-100 characters: letters, numbers, '-' or '_'.",
        )
    return session_id
