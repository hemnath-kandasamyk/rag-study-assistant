"""Pydantic models that describe what the API accepts and returns."""

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Body of POST /api/chat."""

    message: str = Field(..., min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        # Reject messages that are only spaces/newlines
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class Source(BaseModel):
    """A citation shown under an answer, e.g. 'DBMS_Unit2.pptx, Slide 7'."""

    doc_id: int
    file_name: str
    page_or_slide: int
    unit: str  # "Slide", "Page" or "Part"
    label: str  # "DBMS_Unit2.pptx, Slide 7"


class MessageOut(BaseModel):
    """One chat message returned by GET /api/chat/history."""

    id: int
    role: str
    content: str
    sources: list[Source] = Field(default_factory=list)
    created_at: str


class DocumentOut(BaseModel):
    """One uploaded file returned by the document endpoints."""

    id: int
    file_name: str
    file_type: str  # "pdf", "pptx", "docx" or "txt"
    status: str  # "Processing", "Ready" or "Failed"
    created_at: str
