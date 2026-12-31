"""Chunking: split extracted pages into small overlapping pieces for embeddings."""

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from ..config import get_settings
from .extract import Page


@dataclass
class Chunk:
    """A piece of text small enough to embed and send to the LLM."""

    text: str
    page_or_slide: int
    unit: str


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    """
    Split each page / slide separately, so a chunk never crosses a page or slide boundary.
    Defaults: about 800 characters per chunk with 120 characters of overlap (see config.py).
    """
    settings = get_settings()

    # LangChain's splitter tries paragraph breaks first, then line breaks, sentences, spaces...
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[Chunk] = []
    for page in pages:
        for piece in splitter.split_text(page.text):
            cleaned = piece.strip()
            if cleaned:
                chunks.append(
                    Chunk(text=cleaned, page_or_slide=page.page_or_slide, unit=page.unit)
                )
    return chunks
