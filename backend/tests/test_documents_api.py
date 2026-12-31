"""API tests for uploading, listing and deleting documents (POST/GET/DELETE /api/documents)."""

import asyncio

from conftest import DBMS_NOTES, OS_NOTES, headers, upload_file, upload_text

from app import db
from app.config import get_settings
from app.services import ingest, retrieve
from app.services.extract import extract_pages


def _labels(sources: list[dict]) -> list[str]:
    return [source["label"] for source in sources]


def test_upload_txt_makes_it_ready_and_searchable(client, session_id):
    response = upload_text(client, session_id, "dbms.txt", DBMS_NOTES)

    assert response.status_code == 201
    body = response.json()
    assert body["file_name"] == "dbms.txt"
    assert body["file_type"] == "txt"
    assert body["status"] == "Ready"
    assert isinstance(body["id"], int)
    assert "session_id" not in body and "file_hash" not in body  # private fields are not exposed

    # Listed for this session only
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["id"] for doc in listed] == [body["id"]]
    assert client.get("/api/documents", headers=headers("someone-else")).json() == []

    # Vectors are searchable for this session with the right citation unit
    chunks = asyncio.run(retrieve.retrieve_chunks(session_id, "second normal form partial dependencies"))
    assert chunks, "expected the uploaded notes to be found"
    assert chunks[0].doc_id == body["id"]
    assert chunks[0].file_name == "dbms.txt"
    assert chunks[0].page_or_slide == 1
    assert chunks[0].unit == "Part"
    assert chunks[0].source["label"] == "dbms.txt, Part 1"
    # ...and invisible to other sessions
    assert asyncio.run(retrieve.retrieve_chunks("someone-else", "second normal form partial dependencies")) == []

    # The original file is kept on disk under storage/uploads/<session>/<doc_id>.txt
    saved = ingest.upload_path(session_id, body["id"], "txt")
    assert saved.exists() and saved.read_bytes() == DBMS_NOTES.encode("utf-8")


def test_list_documents_is_newest_first(client, session_id):
    first = upload_text(client, session_id, "dbms.txt", DBMS_NOTES).json()
    second = upload_text(client, session_id, "os.txt", OS_NOTES).json()

    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["id"] for doc in listed] == [second["id"], first["id"]]


def test_upload_pptx_docx_pdf_are_ready_with_expected_units(client, session_id):
    from test_extract import make_docx, make_pdf, make_pptx

    pptx = upload_file(client, session_id, "DBMS_Unit2.pptx", make_pptx())
    docx = upload_file(client, session_id, "os.docx", make_docx())
    pdf = upload_file(client, session_id, "cn.pdf", make_pdf(["Computer networks connect hosts with routers."]))

    assert pptx.status_code == 201 and pptx.json()["file_type"] == "pptx"
    assert docx.status_code == 201 and docx.json()["file_type"] == "docx"
    assert pdf.status_code == 201 and pdf.json()["file_type"] == "pdf"
    assert all(doc.json()["status"] == "Ready" for doc in (pptx, docx, pdf))

    # Citation units: Slide for PowerPoint, Page for Word and PDF
    pptx_chunks = asyncio.run(retrieve.retrieve_chunks(session_id, "second normal form partial dependencies composite key"))
    assert any(c.unit == "Slide" and c.page_or_slide == 1 for c in pptx_chunks)
    assert any(c.unit == "Slide" and "Remember: 2NF needs a composite key." in c.text for c in pptx_chunks)
    assert any(c.unit == "Slide" and c.page_or_slide == 2 and "Transitive dependencies" in c.text for c in pptx_chunks)

    docx_chunks = asyncio.run(retrieve.retrieve_chunks(session_id, "database normalization"))
    assert any(c.unit == "Page" and c.page_or_slide == 1 for c in docx_chunks)
    os_chunks = asyncio.run(retrieve.retrieve_chunks(session_id, "operating systems"))
    assert any(c.unit == "Page" and c.page_or_slide == 2 for c in os_chunks)

    pdf_chunks = asyncio.run(retrieve.retrieve_chunks(session_id, "computer networks connect hosts routers"))
    assert pdf_chunks and pdf_chunks[0].unit == "Page" and pdf_chunks[0].page_or_slide == 1


def test_unsupported_file_type_is_rejected_with_clear_message(client, session_id):
    response = upload_file(client, session_id, "virus.exe", b"MZ\x90\x00")

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "Unsupported file type" in detail
    assert "PDF, PPTX, DOCX or TXT" in detail
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_file_without_extension_is_rejected(client, session_id):
    response = upload_file(client, session_id, "readme", b"some notes")
    assert response.status_code == 400
    assert "no file extension" in response.json()["detail"]


def test_legacy_ppt_and_doc_files_get_a_conversion_hint(client, session_id):
    ppt = upload_file(client, session_id, "old.ppt", b"legacy powerpoint")
    assert ppt.status_code == 400
    assert "'.ppt'" in ppt.json()["detail"]
    assert "'.pptx'" in ppt.json()["detail"]

    doc = upload_file(client, session_id, "old.doc", b"legacy word")
    assert doc.status_code == 400
    assert "'.doc'" in doc.json()["detail"]
    assert "'.docx'" in doc.json()["detail"]


def test_empty_file_is_rejected(client, session_id):
    response = upload_file(client, session_id, "empty.txt", b"")

    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_file_larger_than_limit_is_rejected(client, session_id, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 0.001)  # about 1 KB

    response = upload_file(client, session_id, "big.txt", b"x" * 5000)

    assert response.status_code == 413
    assert "too large" in response.json()["detail"]
    assert "big.txt" in response.json()["detail"]
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_duplicate_file_in_same_session_is_rejected(client, session_id):
    assert upload_text(client, session_id, "dbms.txt", DBMS_NOTES).status_code == 201

    duplicate = upload_text(client, session_id, "dbms_copy.txt", DBMS_NOTES)

    assert duplicate.status_code == 409
    detail = duplicate.json()["detail"]
    assert "already uploaded 'dbms.txt'" in detail
    # Only the first upload is listed
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["file_name"] for doc in listed] == ["dbms.txt"]


def test_same_file_can_be_uploaded_in_another_session(client, session_id):
    assert upload_text(client, session_id, "dbms.txt", DBMS_NOTES).status_code == 201

    other = upload_text(client, "other-session", "dbms.txt", DBMS_NOTES)
    assert other.status_code == 201


def test_unreadable_pdf_is_marked_failed_with_clear_message(client, session_id):
    response = upload_file(client, session_id, "broken.pdf", b"this is definitely not a pdf")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "Could not read this PDF file" in detail["message"]
    failed = detail["document"]
    assert failed["status"] == "Failed"
    assert failed["file_name"] == "broken.pdf"

    # The failed row is kept so the user sees it, but nothing is searchable
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["status"] for doc in listed] == ["Failed"]
    assert asyncio.run(retrieve.retrieve_chunks(session_id, "normalization")) == []
    assert not ingest.upload_path(session_id, failed["id"], "pdf").exists()


def test_text_file_with_only_spaces_is_marked_failed(client, session_id):
    response = upload_text(client, session_id, "blank.txt", "   \n\n\t  ")

    assert response.status_code == 422
    assert "No readable text" in response.json()["detail"]["message"]
    assert response.json()["detail"]["document"]["status"] == "Failed"


def test_failed_upload_can_be_retried(client, session_id):
    first = upload_file(client, session_id, "broken.pdf", b"not a pdf")
    first_id = first.json()["detail"]["document"]["id"]

    # Uploading the exact same bytes again replaces the earlier failed attempt
    second = upload_file(client, session_id, "broken.pdf", b"not a pdf")

    assert second.status_code == 422
    assert second.json()["detail"]["document"]["id"] != first_id
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert len(listed) == 1 and listed[0]["status"] == "Failed"

    # A valid file with the same name works afterwards
    fixed = upload_text(client, session_id, "fixed.txt", DBMS_NOTES)
    assert fixed.status_code == 201 and fixed.json()["status"] == "Ready"


def test_failed_document_can_be_deleted(client, session_id):
    failed = upload_file(client, session_id, "broken.pdf", b"not a pdf").json()["detail"]["document"]

    response = client.delete(f"/api/documents/{failed['id']}", headers=headers(session_id))

    assert response.status_code == 200
    assert response.json() == {"deleted": failed["id"]}
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_delete_removes_vectors_and_saved_file(client, session_id):
    doc = upload_text(client, session_id, "dbms.txt", DBMS_NOTES).json()
    assert asyncio.run(retrieve.retrieve_chunks(session_id, "second normal form partial dependencies"))

    response = client.delete(f"/api/documents/{doc['id']}", headers=headers(session_id))

    assert response.status_code == 200
    assert response.json() == {"deleted": doc["id"]}
    assert client.get("/api/documents", headers=headers(session_id)).json() == []
    assert asyncio.run(retrieve.retrieve_chunks(session_id, "second normal form partial dependencies")) == []
    assert not ingest.upload_path(session_id, doc["id"], "txt").exists()


def test_cannot_delete_another_sessions_document(client, session_id):
    doc = upload_text(client, session_id, "dbms.txt", DBMS_NOTES).json()

    response = client.delete(f"/api/documents/{doc['id']}", headers=headers("intruder-session"))

    assert response.status_code == 404
    assert response.json()["detail"] == "File not found."
    # Still there for the owner
    assert len(client.get("/api/documents", headers=headers(session_id)).json()) == 1


def test_delete_unknown_document_returns_404(client, session_id):
    response = client.delete("/api/documents/999999", headers=headers(session_id))
    assert response.status_code == 404


def test_missing_or_invalid_session_header_is_rejected(client):
    no_header = client.post("/api/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert no_header.status_code == 400
    assert no_header.json()["detail"] == "Missing X-Session-Id header."

    bad = client.get("/api/documents", headers={"X-Session-Id": "../etc/passwd!"})
    assert bad.status_code == 400
    assert "X-Session-Id must be" in bad.json()["detail"]

    assert client.get("/api/documents").status_code == 400


def test_file_name_is_cleaned_before_saving(client, session_id):
    response = upload_file(client, session_id, "..\\..\\my notes\\unit1.txt", b"Networks use routers and switches.")

    assert response.status_code == 201
    assert response.json()["file_name"] == "unit1.txt"


def test_stale_processing_documents_become_failed_on_startup(client, session_id):
    stuck = db.create_document(session_id, "stuck.pdf", "pdf", "hash-stuck", status="Processing")

    changed = db.fail_stale_processing_documents()

    assert changed >= 1
    assert db.get_document(stuck["id"])["status"] == "Failed"
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert listed[0]["status"] == "Failed"


def test_upload_rate_limit_returns_429(client, session_id, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_rate_limit_per_minute", 1)
    first = upload_text(client, session_id, "one.txt", "First file about database normalization.")
    assert first.status_code == 201

    second = upload_text(client, session_id, "two.txt", "Second file about operating systems.")

    assert second.status_code == 429
    assert "Too many requests" in second.json()["detail"]
    assert "retry-after" in {key.lower() for key in second.headers}
    # The blocked upload was never saved
    listed = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["file_name"] for doc in listed] == ["one.txt"]


def test_extract_txt_groups_long_text_into_parts():
    paragraphs = [f"Paragraph {i}: " + ("routers forward packets " * 20) for i in range(6)]
    pages = extract_pages("txt", "\n\n".join(paragraphs).encode("utf-8"))

    assert len(pages) >= 2
    assert [page.unit for page in pages] == ["Part"] * len(pages)
    assert [page.page_or_slide for page in pages] == list(range(1, len(pages) + 1))


def test_upload_invalid_x_session_id_rejected(client):
    response = upload_file(client, "bad session!", "notes.txt", b"hello")
    assert response.status_code == 400
    assert "X-Session-Id must be" in response.json()["detail"]


def test_clean_file_name_handles_paths_control_chars_and_length():
    from app.routes.documents import MAX_FILE_NAME_CHARS, _clean_file_name

    assert _clean_file_name("C:\\Users\\me\\Desktop\\notes.txt") == "notes.txt"
    assert _clean_file_name("/home/me/notes.pdf") == "notes.pdf"
    assert _clean_file_name("unit\u202e2\n.txt") == "unit2.txt"
    assert _clean_file_name("   ") == ""
    assert _clean_file_name(None) == ""

    long_name = _clean_file_name("a" * 300 + ".pptx")
    assert len(long_name) == MAX_FILE_NAME_CHARS
    assert long_name.endswith(".pptx")


def test_upload_without_a_file_name_is_rejected(client, session_id):
    response = upload_file(client, session_id, "..\\..\\", b"some notes")
    assert response.status_code == 400
    assert "file name is missing" in response.json()["detail"]
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_long_file_name_is_shortened_and_searchable(client, session_id):
    long_name = "unit" + "x" * 260 + ".txt"
    response = upload_text(client, session_id, long_name, DBMS_NOTES)

    assert response.status_code == 201
    saved_name = response.json()["file_name"]
    assert len(saved_name) <= 180 and saved_name.endswith(".txt")


def test_huge_request_is_rejected_before_reading_the_file(client, session_id, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 0.001)  # about 1 KB

    response = upload_file(client, session_id, "huge.txt", b"x" * (2 * 1024 * 1024))

    assert response.status_code == 413
    assert "too large" in response.json()["detail"]
    assert client.get("/api/documents", headers=headers(session_id)).json() == []


def test_missing_file_field_returns_a_readable_message(client, session_id):
    response = client.post("/api/documents", headers=headers(session_id))

    assert response.status_code == 422
    body = response.json()
    assert isinstance(body["detail"], str)
    assert "No file was received" in body["detail"]


def test_responses_carry_basic_security_headers(client):
    response = client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_security_headers_are_present_on_error_responses(client):
    response = client.get("/api/documents")  # missing session header -> 400

    assert response.status_code == 400
    assert response.headers["x-content-type-options"] == "nosniff"


def test_interrupted_processing_is_marked_failed_and_its_partial_file_removed(client, session_id):
    from app.main import cleanup_stale_processing

    stuck = db.create_document(session_id, "stuck.txt", "txt", "hash-stuck-file", status="Processing")
    ingest.save_upload_file(session_id, stuck["id"], "txt", b"partial upload")
    saved = ingest.upload_path(session_id, stuck["id"], "txt")
    assert saved.exists()

    asyncio.run(cleanup_stale_processing())

    assert db.get_document(stuck["id"])["status"] == "Failed"
    assert not saved.exists()
    # A normal document is left alone
    ok = upload_text(client, session_id, "good.txt", "Normalization removes redundancy.")
    assert ok.status_code == 201
    asyncio.run(cleanup_stale_processing())
    assert db.get_document(ok.json()["id"])["status"] == "Ready"


def test_upload_ip_rate_limit_applies_across_sessions(client, session_id, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_ip_rate_limit_per_minute", 1)
    first = upload_text(client, session_id, "one.txt", "First file about database normalization.")
    assert first.status_code == 201

    # A different session id does not get around the per-address limit
    second = upload_text(client, "brand-new-session", "two.txt", "Second file about operating systems.")

    assert second.status_code == 429
    assert "Too many requests" in second.json()["detail"]
