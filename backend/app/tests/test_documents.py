"""Upload, extraction, listing and deletion."""
import io
import os

import pytest
from pypdf import PdfReader, PdfWriter

from app.core.config import settings
from app.core.dependencies import get_document_processor
from app.tests.fakes import make_docx, make_pdf


def indexed_text(doc_id: str) -> str:
    store = get_document_processor().get_vectorstore()
    return "\n".join(store.get(where={"document_id": doc_id})["documents"])


def stored_file_count() -> int:
    return len(os.listdir(settings.upload_dir_abs))


def test_upload_list_delete(client, upload):
    resp = upload(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["filename"] == "loan.pdf"
    assert body["chunk_count"] == 1
    assert body["status"] == "processed"

    listed = client.get("/api/documents").json()
    assert listed["total"] == 1
    assert listed["documents"][0]["document_id"] == body["document_id"]
    files = stored_file_count()

    assert client.delete(f"/api/documents/{body['document_id']}").status_code == 204
    assert client.get("/api/documents").json()["total"] == 0
    assert indexed_text(body["document_id"]) == ""
    assert stored_file_count() == files - 1
    assert client.delete(f"/api/documents/{body['document_id']}").status_code == 404


@pytest.mark.parametrize(
    "name, content, status",
    [
        ("notes.txt", b"hello", 400),
        ("broken.pdf", b"not a pdf", 422),
        ("broken.docx", b"not a docx", 422),
        ("blank.pdf", make_pdf(""), 422),
    ],
)
def test_bad_files_are_refused_and_not_kept(client, upload, name, content, status):
    before = stored_file_count()
    assert upload(client, name, content).status_code == status
    assert stored_file_count() == before


def test_empty_file(client):
    resp = client.post("/api/documents/upload", files={"file": ("empty.pdf", b"")})
    assert resp.status_code == 400


def test_too_large(client, anonymous, upload):
    just_over = b"%PDF-1.4" + b"x" * (50 * 1024 * 1024)
    assert upload(client, "big.pdf", just_over).status_code == 413
    # Far over: refused before the body is read, even without signing in.
    assert upload(anonymous, "big.pdf", just_over + b"x" * 2 * 1024 * 1024).status_code == 413


def test_docx_tables_are_indexed_in_order(client, upload):
    content = make_docx(
        ["Key terms of the loan."],
        [["Term", "Value"], ["Interest rate", "7.25%"], ["Tenure", "240 months"]],
    )
    doc_id = upload(client, "terms.docx", content).json()["document_id"]
    assert indexed_text(doc_id) == (
        "Key terms of the loan.\nTerm | Value\nInterest rate | 7.25%\nTenure | 240 months"
    )


def test_docx_merged_cells_appear_once(client, upload):
    import docx

    document = docx.Document()
    table = document.add_table(1, 3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Borrower"
    table.cell(0, 2).text = "Asha"
    buffer = io.BytesIO()
    document.save(buffer)
    doc_id = upload(client, "merged.docx", buffer.getvalue()).json()["document_id"]
    assert indexed_text(doc_id) == "Borrower | Asha"


def test_scanned_pages_are_transcribed(client, upload, gemini):
    gemini.reply = "Sanctioned amount | 45,00,000"
    resp = upload(client, "scan.pdf", make_pdf("Typed cover page.", None))
    assert resp.status_code == 201
    assert len(gemini.calls) == 1  # only the scanned page goes to the model

    media = gemini.calls[0][1][0].content[1]
    assert media["mime_type"] == "application/pdf"

    store = get_document_processor().get_vectorstore()
    found = store.get(where={"document_id": resp.json()["document_id"]})
    by_page = {m["page_num"]: d for m, d in zip(found["metadatas"], found["documents"])}
    assert by_page == {1: "Typed cover page.", 2: "Sanctioned amount | 45,00,000"}


def test_too_many_scanned_pages(client, upload, monkeypatch):
    monkeypatch.setattr(settings, "ocr_max_pages", 1)
    resp = upload(client, "scan.pdf", make_pdf(None, None))
    assert resp.status_code == 422
    assert "2 scanned pages" in resp.json()["detail"]


def test_password_protected_pdf(client, upload):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf("Secret terms."))))
    writer.encrypt("hunter2", algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    resp = upload(client, "locked.pdf", buffer.getvalue())
    assert resp.status_code == 422
    assert "password-protected" in resp.json()["detail"]


def test_failed_upload_leaves_nothing_behind(client, upload, monkeypatch):
    processor = get_document_processor()
    before = stored_file_count()
    chunks_before = len(processor.get_vectorstore().get()["ids"])

    def fail(*_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(processor, "_save_meta", fail)  # the last step, after indexing
    assert upload(client).status_code == 500
    assert stored_file_count() == before
    assert len(processor.get_vectorstore().get()["ids"]) == chunks_before
    assert client.get("/api/documents").json()["total"] == 0


def test_document_limit(client, upload, monkeypatch):
    monkeypatch.setattr(settings, "max_documents_per_user", 1)
    assert upload(client).status_code == 201
    assert upload(client).status_code == 409
