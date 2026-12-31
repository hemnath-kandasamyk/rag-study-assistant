"""Retrieval: find the notes chunks that best answer a question, with citations."""

import asyncio
from dataclasses import dataclass

from ..config import get_settings
from . import embeddings, vectorstore


class RetrievalError(Exception):
    """Raised when searching the notes fails (friendly message for the user)."""


@dataclass
class RetrievedChunk:
    """One matching chunk from the student's notes, with its citation."""

    text: str
    similarity: float
    doc_id: int
    file_name: str
    page_or_slide: int
    unit: str  # "Slide", "Page" or "Part"

    @property
    def source(self) -> dict:
        """Citation in the API shape, e.g. label = 'DBMS_Unit2.pptx, Slide 7'."""
        return {
            "doc_id": self.doc_id,
            "file_name": self.file_name,
            "page_or_slide": self.page_or_slide,
            "unit": self.unit,
            "label": f"{self.file_name}, {self.unit} {self.page_or_slide}",
        }


def _search_in_thread(question: str, session_id: str, top_k: int) -> list[dict]:
    """Embed the question and search ChromaDB (blocking, so it runs in a worker thread)."""
    try:
        query_vector = embeddings.embed_query(question)
    except embeddings.EmbeddingError as exc:
        raise RetrievalError(str(exc)) from exc
    try:
        return vectorstore.search(session_id, query_vector, top_k)
    except vectorstore.VectorStoreError as exc:
        raise RetrievalError(str(exc)) from exc


async def retrieve_chunks(session_id: str, question: str) -> list[RetrievedChunk]:
    """
    Search this session's notes for the question:
    1. Embed the question.
    2. Fetch the top 5 most similar chunks.
    3. Drop chunks whose similarity is below the threshold (not relevant enough).
    """
    settings = get_settings()
    hits = await asyncio.to_thread(_search_in_thread, question, session_id, settings.retrieval_top_k)

    relevant: list[RetrievedChunk] = []
    for hit in hits:
        if hit["similarity"] < settings.similarity_threshold:
            continue
        relevant.append(
            RetrievedChunk(
                text=hit["text"],
                similarity=hit["similarity"],
                doc_id=hit["doc_id"],
                file_name=hit["file_name"],
                page_or_slide=hit["page_or_slide"],
                unit=hit["unit"],
            )
        )
    return relevant


def unique_sources(chunks: list[RetrievedChunk]) -> list[dict]:
    """Build one citation per file + page/slide, keeping the order of relevance."""
    seen: set[tuple[int, int]] = set()
    sources: list[dict] = []
    for chunk in chunks:
        key = (chunk.doc_id, chunk.page_or_slide)
        if key in seen:
            continue
        seen.add(key)
        sources.append(chunk.source)
    return sources


def build_context(chunks: list[RetrievedChunk]) -> str:
    """Format the retrieved chunks as labelled excerpts for the LLM prompt."""
    if not chunks:
        return ""
    blocks = [
        f"[Excerpt {index} - Source: {chunk.source['label']}]\n{chunk.text}"
        for index, chunk in enumerate(chunks, start=1)
    ]
    return "Notes excerpts (retrieved from the student's uploaded files):\n\n" + "\n\n---\n\n".join(blocks)
