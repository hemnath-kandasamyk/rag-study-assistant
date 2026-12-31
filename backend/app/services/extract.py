"""Text extraction: turn an uploaded file (PDF, PPTX, DOCX, TXT) into pages of text.

Each page keeps its page number, slide number or part number, so answers can
cite exactly where the information came from.
"""

from dataclasses import dataclass
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn as docx_tag
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader


class ExtractionError(Exception):
    """Raised when a file cannot be read or contains no usable text."""


# Allowed upload types: extension -> file_type stored in the database
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".pptx": "pptx",
    ".docx": "docx",
    ".txt": "txt",
}

# Old formats that must be saved in the newer format first
LEGACY_EXTENSIONS: dict[str, str] = {".ppt": "pptx", ".doc": "docx"}

# For TXT files (which have no real pages), paragraphs are grouped into parts of about this size
TXT_PART_CHARS = 1500


@dataclass
class Page:
    """One page / slide / part of extracted text."""

    page_or_slide: int  # 1-based number
    unit: str  # "Page", "Slide" or "Part"
    text: str


def extract_pages(file_type: str, data: bytes) -> list[Page]:
    """Extract text from file bytes. Raises ExtractionError with a friendly message on failure."""
    extractors = {
        "pdf": _extract_pdf,
        "pptx": _extract_pptx,
        "docx": _extract_docx,
        "txt": _extract_txt,
    }
    extractor = extractors.get(file_type)
    if extractor is None:
        raise ExtractionError(f"Unsupported file type: {file_type}")

    try:
        pages = extractor(data)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(
            f"Could not read this {file_type.upper()} file. It may be damaged or not a real {file_type.upper()} file."
        ) from exc

    # Keep only pages that actually contain text
    pages = [page for page in pages if page.text.strip()]
    if not pages:
        raise ExtractionError(
            "No readable text was found in this file. Scanned pages and handwritten notes (images) are not supported, "
            "and an empty file cannot be used."
        )
    return pages


# ---------------------------------------------------------------------------
# PDF: one Page per PDF page (pypdf)
# ---------------------------------------------------------------------------

def _extract_pdf(data: bytes) -> list[Page]:
    reader = PdfReader(BytesIO(data))

    if reader.is_encrypted:
        # Try an empty password (some PDFs are only "locked" for editing)
        try:
            unlocked = reader.decrypt("")
        except Exception:
            unlocked = 0
        if not unlocked:
            raise ExtractionError(
                "This PDF is password-protected. Remove the password, save the file again and upload the unlocked copy."
            )

    pages: list[Page] = []
    for number, pdf_page in enumerate(reader.pages, start=1):
        try:
            text = pdf_page.extract_text() or ""
        except Exception:
            text = ""  # a single broken page should not stop the whole file
        pages.append(Page(page_or_slide=number, unit="Page", text=text))
    return pages


# ---------------------------------------------------------------------------
# PPTX: one Slide per slide, including text boxes, tables and speaker notes
# ---------------------------------------------------------------------------

def _shape_texts(shape) -> list[str]:
    """Collect text lines from one shape (also handles grouped shapes and tables)."""
    texts: list[str] = []

    # A group shape contains other shapes: collect from each child
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            texts.extend(_shape_texts(child))
        return texts

    # Normal text boxes, titles, subtitles...
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for paragraph in shape.text_frame.paragraphs:
            line = paragraph.text.strip()
            if line:
                texts.append(line)

    # Tables on the slide
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            line = " | ".join(cell for cell in cells if cell)
            if line:
                texts.append(line)

    return texts


def _extract_pptx(data: bytes) -> list[Page]:
    presentation = Presentation(BytesIO(data))
    pages: list[Page] = []

    for number, slide in enumerate(presentation.slides, start=1):
        lines: list[str] = []
        for shape in slide.shapes:
            lines.extend(_shape_texts(shape))

        # Speaker notes are study material too, so include them on the same slide
        if slide.has_notes_slide:
            notes_frame = slide.notes_slide.notes_text_frame
            if notes_frame is not None:
                notes = notes_frame.text.strip()
                if notes:
                    lines.append("Speaker notes: " + notes)

        pages.append(Page(page_or_slide=number, unit="Slide", text="\n".join(lines)))
    return pages


# ---------------------------------------------------------------------------
# DOCX: paragraphs and tables in order; explicit page breaks start a new Page
# ---------------------------------------------------------------------------

def _extract_docx(data: bytes) -> list[Page]:
    document = Document(BytesIO(data))
    pages: list[str] = [""]  # pages[0] is "Page 1"

    def new_page() -> None:
        pages.append("")

    # Walk the top-level body elements so paragraphs and tables stay in document order
    for child in document.element.body.iterchildren():
        if child.tag == docx_tag("w:p"):
            paragraph = Paragraph(child, document)
            # "Page break before" starts a new page (unless the current page is still empty)
            if paragraph.paragraph_format.page_break_before and pages[-1].strip():
                new_page()

            # Walk the text runs in order. Only real run content is read: a paragraph
            # also contains formatting XML (for example w:pPr/w:tabs/w:tab for tab stops),
            # which must never end up in the extracted text.
            for run in child.iter(docx_tag("w:r")):
                for node in run:
                    if node.tag == docx_tag("w:t") and node.text:
                        pages[-1] += node.text
                    elif node.tag == docx_tag("w:tab"):
                        pages[-1] += "\t"
                    elif node.tag == docx_tag("w:br"):
                        # <w:br w:type="page"/> is an explicit page break; other breaks are new lines
                        if node.get(docx_tag("w:type")) == "page":
                            new_page()
                        else:
                            pages[-1] += "\n"
                    elif node.tag == docx_tag("w:cr"):
                        pages[-1] += "\n"
                    elif node.tag == docx_tag("w:noBreakHyphen"):
                        pages[-1] += "-"
                    elif node.tag == docx_tag("w:lastRenderedPageBreak"):
                        # Word records where it rendered a page break; use it as a boundary too
                        if pages[-1].strip():
                            new_page()
            pages[-1] += "\n"

        elif child.tag == docx_tag("w:tbl"):
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                line = " | ".join(cell for cell in cells if cell)
                if line:
                    pages[-1] += line + "\n"

    # Keep the original page numbers, then drop pages without text
    return [Page(page_or_slide=number, unit="Page", text=text.strip()) for number, text in enumerate(pages, start=1) if text.strip()]


# ---------------------------------------------------------------------------
# TXT: plain text; paragraphs are grouped into "Part 1", "Part 2", ...
# ---------------------------------------------------------------------------

def _decode_text(data: bytes) -> str:
    """Decode text files that may be UTF-8 (with or without BOM), UTF-16 or Windows-1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")  # never fails


# Characters that are fine in plain text; anything else in the C0/C1 control range is suspicious
_ALLOWED_CONTROL_CHARS = {"\n", "\r", "\t", "\f"}


def _looks_binary(text: str) -> bool:
    """True when decoded text is really binary data (for example a renamed .docx or .exe)."""
    sample = text[:4000]
    if not sample:
        return False
    if "\x00" in sample:
        return True
    suspicious = sum(
        1
        for ch in sample
        if ch not in _ALLOWED_CONTROL_CHARS and (ord(ch) < 32 or 127 <= ord(ch) < 160 or ch == "\ufffd")
    )
    return suspicious / len(sample) > 0.02


def _extract_txt(data: bytes) -> list[Page]:
    text = _decode_text(data).lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if _looks_binary(text):
        raise ExtractionError(
            "This file does not look like plain text. Save your notes as a UTF-8 .txt file, "
            "or upload the original PDF, PPTX or DOCX file instead."
        )

    # Split into paragraphs (blank lines if present, otherwise single new lines)
    separator = "\n\n" if "\n\n" in text else "\n"
    paragraphs = [part.strip() for part in text.split(separator) if part.strip()]

    # Group paragraphs into parts of about TXT_PART_CHARS characters
    parts: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 2 > TXT_PART_CHARS:
            parts.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        parts.append(current)

    return [Page(page_or_slide=number, unit="Part", text=part) for number, part in enumerate(parts, start=1)]
