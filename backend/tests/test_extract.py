"""Tests for text extraction from TXT, PPTX, DOCX and PDF files."""

from io import BytesIO

import pytest
from docx import Document
from pptx import Presentation
from pptx.util import Inches

from app.services.extract import ExtractionError, extract_pages


# ---------------------------------------------------------------------------
# Helpers that build small real files in memory
# ---------------------------------------------------------------------------

def make_pptx() -> bytes:
    """Two slides: slide 1 has a text box + speaker notes, slide 2 has a table."""
    presentation = Presentation()
    layout = presentation.slide_layouts[6]  # blank layout

    slide1 = presentation.slides.add_slide(layout)
    box = slide1.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
    box.text_frame.text = "Second Normal Form removes partial dependencies"
    slide1.notes_slide.notes_text_frame.text = "Remember: 2NF needs a composite key."

    slide2 = presentation.slides.add_slide(layout)
    table_shape = slide2.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(6), Inches(2))
    table = table_shape.table
    table.cell(0, 0).text = "Normal Form"
    table.cell(0, 1).text = "Removes"
    table.cell(1, 0).text = "3NF"
    table.cell(1, 1).text = "Transitive dependencies"

    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def make_docx() -> bytes:
    """Two pages separated by a real page break."""
    document = Document()
    document.add_paragraph("Page one talks about database normalization.")
    document.add_page_break()
    document.add_paragraph("Page two talks about operating systems.")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_docx_without_text() -> bytes:
    document = Document()
    document.add_paragraph("   ")  # only whitespace -> no usable text
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(pages: list[str]) -> bytes:
    """Build a tiny valid text PDF by hand (catalog, pages, font, content streams, xref)."""
    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    page_count = len(pages)
    font_obj = 3 + 2 * page_count  # object number of the font (after pages + page/content pairs)

    # Object 1 = catalog, object 2 = page tree, then per page: page object + content stream
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{3 + 2 * i} 0 R' for i in range(page_count))}] /Count {page_count} >>".encode(),
    ]
    for index, text in enumerate(pages):
        page_obj = 3 + 2 * index
        content_obj = page_obj + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj} 0 R >> >> /Contents {content_obj} 0 R >>".encode()
        )
        stream = f"BT /F1 18 Tf 72 720 Td ({escape(text)}) Tj ET".encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    # Write the file and remember where every object starts (needed for the xref table)
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode())
    return bytes(output)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_txt_splits_into_parts():
    text = "\n\n".join(f"Paragraph {i}: " + ("database normalization " * 25) for i in range(4))
    pages = extract_pages("txt", text.encode("utf-8"))

    assert len(pages) >= 2  # long text is grouped into several parts
    assert [page.page_or_slide for page in pages] == list(range(1, len(pages) + 1))
    assert all(page.unit == "Part" for page in pages)
    joined = "\n".join(page.text for page in pages)
    assert "Paragraph 0" in joined and "Paragraph 3" in joined


def test_txt_decodes_windows_1252():
    data = "Café notes – naïve résumé".encode("cp1252")
    pages = extract_pages("txt", data)
    assert "Café" in pages[0].text


def test_txt_with_only_spaces_has_no_text():
    with pytest.raises(ExtractionError, match="No readable text"):
        extract_pages("txt", b"   \n\n \t  ")


def test_pptx_reads_slides_tables_and_speaker_notes():
    pages = extract_pages("pptx", make_pptx())

    assert [(p.page_or_slide, p.unit) for p in pages] == [(1, "Slide"), (2, "Slide")]
    assert "Second Normal Form removes partial dependencies" in pages[0].text
    assert "Remember: 2NF needs a composite key." in pages[0].text  # speaker notes included
    assert "3NF | Transitive dependencies" in pages[1].text  # table cells joined with " | "


def test_docx_page_break_starts_a_new_page():
    pages = extract_pages("docx", make_docx())

    assert [(p.page_or_slide, p.unit) for p in pages] == [(1, "Page"), (2, "Page")]
    assert "database normalization" in pages[0].text
    assert "operating systems" in pages[1].text
    assert "operating systems" not in pages[0].text


def test_docx_without_text_raises():
    with pytest.raises(ExtractionError, match="No readable text"):
        extract_pages("docx", make_docx_without_text())


def test_docx_tab_stop_formatting_is_not_extracted_as_text():
    """A custom tab stop (formatting) must not add a stray tab, while a real run tab is kept."""
    from docx.shared import Inches

    document = Document()
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(2))
    paragraph.add_run("Name:")
    paragraph.add_run().add_tab()
    paragraph.add_run("Normalization")

    buffer = BytesIO()
    document.save(buffer)
    pages = extract_pages("docx", buffer.getvalue())

    assert len(pages) == 1
    # Exactly the one real tab between "Name:" and "Normalization" (none from the tab stop)
    assert pages[0].text.count("\t") == 1
    assert "Name:\tNormalization" in pages[0].text


def test_docx_tables_and_later_pages_stay_in_order():
    document = Document()
    document.add_paragraph("First page text about paging")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Term"
    table.cell(0, 1).text = "Meaning"
    document.add_page_break()
    document.add_paragraph("Second page text about deadlock")

    buffer = BytesIO()
    document.save(buffer)
    pages = extract_pages("docx", buffer.getvalue())

    assert [(p.page_or_slide, p.unit) for p in pages] == [(1, "Page"), (2, "Page")]
    assert "paging" in pages[0].text and "Term | Meaning" in pages[0].text
    assert "deadlock" in pages[1].text and "paging" not in pages[1].text


def test_renamed_binary_file_is_not_read_as_text():
    """A .docx or .exe renamed to .txt must be rejected instead of becoming garbage notes."""
    with pytest.raises(ExtractionError, match="does not look like plain text"):
        extract_pages("txt", b"PK\x03\x04\x14\x00\x06\x00\x08\x00" + bytes(range(256)))

    with pytest.raises(ExtractionError, match="does not look like plain text"):
        extract_pages("txt", b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00" * 20)


def test_txt_with_bom_is_decoded_without_the_marker():
    pages = extract_pages("txt", "\ufeffFirst note about normalization.".encode("utf-8"))
    assert pages[0].text == "First note about normalization."


def test_pdf_extracts_pages_separately():
    pdf = make_pdf(["Normalization reduces redundancy", "Normalization removes partial dependencies"])
    pages = extract_pages("pdf", pdf)

    assert [(p.page_or_slide, p.unit) for p in pages] == [(1, "Page"), (2, "Page")]
    assert "Normalization reduces redundancy" in pages[0].text
    assert "partial dependencies" in pages[1].text


def test_corrupt_pdf_gives_friendly_error():
    with pytest.raises(ExtractionError, match="Could not read this PDF file"):
        extract_pages("pdf", b"this is definitely not a pdf")


def test_unsupported_file_type_is_rejected():
    with pytest.raises(ExtractionError, match="Unsupported file type"):
        extract_pages("exe", b"MZ...")
