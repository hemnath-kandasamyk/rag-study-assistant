"""Tests for chunking: size, overlap and never crossing a page or slide."""

from app.services.chunk import chunk_pages
from app.services.extract import Page


def test_long_page_is_split_into_overlapping_chunks():
    sentences = [f"Normalization rule number {i} keeps tables clean and consistent." for i in range(40)]
    page = Page(page_or_slide=1, unit="Slide", text=" ".join(sentences))

    chunks = chunk_pages([page])

    assert len(chunks) > 3
    # Every chunk stays within the configured size (800 characters by default)
    assert all(len(chunk.text) <= 800 for chunk in chunks)
    assert all(chunk.page_or_slide == 1 and chunk.unit == "Slide" for chunk in chunks)
    # Neighbouring chunks overlap: the start of chunk 2 appears at the end of chunk 1
    assert chunks[1].text[:30] in chunks[0].text
    # Nothing is lost at the end of the page
    assert "rule number 39" in chunks[-1].text


def test_chunks_never_cross_pages_or_slides():
    page1 = Page(page_or_slide=1, unit="Slide", text="Alpha topic. " * 100)  # 1300 chars -> 2+ chunks
    page2 = Page(page_or_slide=2, unit="Slide", text="Beta topic. " * 100)

    chunks = chunk_pages([page1, page2])

    from_first = [chunk for chunk in chunks if chunk.page_or_slide == 1]
    from_second = [chunk for chunk in chunks if chunk.page_or_slide == 2]
    assert len(from_first) >= 2 and len(from_second) >= 2
    # No chunk mixes text from both slides
    assert all("Alpha" in chunk.text and "Beta" not in chunk.text for chunk in from_first)
    assert all("Beta" in chunk.text and "Alpha" not in chunk.text for chunk in from_second)


def test_short_page_gives_exactly_one_chunk():
    chunks = chunk_pages([Page(page_or_slide=7, unit="Slide", text="  Short slide text.  ")])
    assert len(chunks) == 1
    assert chunks[0].text == "Short slide text."
    assert chunks[0].page_or_slide == 7
    assert chunks[0].unit == "Slide"


def test_blank_pages_produce_no_chunks():
    pages = [
        Page(page_or_slide=1, unit="Page", text="   \n  "),
        Page(page_or_slide=2, unit="Page", text=""),
    ]
    assert chunk_pages(pages) == []
