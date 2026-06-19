"""Step 2 測試：文件上傳、目錄（catalogue）與持久化。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.document_store import DocumentStore, get_document_store

# 用幾個 bytes 代替真正的二進位文件；Step 2 不做解析。
PDF_BYTES = b"%PDF-1.4 fake pdf body"


@pytest.fixture
def store(tmp_path):
    """以暫存目錄為後端的隔離 DocumentStore。"""
    return DocumentStore(tmp_path / "uploads")


@pytest.fixture
def client(store):
    """將 document store 依賴覆寫為暫存 store 的 TestClient。"""
    app.dependency_overrides[get_document_store] = lambda: store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_upload_pdf_returns_metadata(client):
    response = client.post(
        "/documents",
        files={"file": ("report.pdf", PDF_BYTES, "application/pdf")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "report.pdf"
    assert body["content_type"] == "application/pdf"
    assert body["size_bytes"] == len(PDF_BYTES)
    assert body["status"] == "uploaded"
    assert body["document_id"]
    assert body["uploaded_at"]


def test_upload_rejects_unsupported_type(client):
    response = client.post(
        "/documents",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_upload_rejects_empty_file(client):
    response = client.post(
        "/documents",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_rejects_oversized_file(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    response = client.post(
        "/documents",
        files={"file": ("big.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 413


def test_list_documents_includes_uploaded(client):
    client.post(
        "/documents",
        files={"file": ("a.docx", b"docx-bytes", "application/octet-stream")},
    )
    response = client.get("/documents")
    assert response.status_code == 200
    docs = response.json()
    assert len(docs) == 1
    assert docs[0]["filename"] == "a.docx"
    # 由副檔名決定標準 content type
    assert docs[0]["content_type"].endswith("wordprocessingml.document")


def test_get_document_roundtrip(client):
    created = client.post(
        "/documents",
        files={"file": ("deck.pptx", b"pptx-bytes", "application/octet-stream")},
    ).json()

    response = client.get(f"/documents/{created['document_id']}")
    assert response.status_code == 200
    assert response.json()["document_id"] == created["document_id"]


def test_get_unknown_document_returns_404(client):
    response = client.get("/documents/does-not-exist")
    assert response.status_code == 404


def test_store_persists_across_instances(tmp_path):
    """對同一目錄建立新的 store 實例時，應能還原出 registry。"""
    root = tmp_path / "uploads"
    first = DocumentStore(root)
    saved = first.save("x.pdf", "application/pdf", PDF_BYTES)

    reopened = DocumentStore(root)
    recovered = reopened.get(saved.document_id)
    assert recovered is not None
    assert recovered.filename == "x.pdf"
    assert reopened.path_for(saved.document_id).exists()
