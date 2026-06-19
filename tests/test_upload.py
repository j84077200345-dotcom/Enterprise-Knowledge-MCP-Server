"""文件上傳測試：上傳、目錄（catalogue）、持久化與自動索引。

上傳端點會在存檔後直接觸發索引 pipeline。為了讓這些測試保持快速且離線，
我們用 ``get_indexer`` 依賴覆寫，把真正的 pipeline 換成不需要 Docling／模型的
替身（stub）。pipeline 本身的端對端行為由其他測試（解析／切塊／索引）覆蓋。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.document_store import DocumentStore, get_document_store
from app.services.pipeline import get_indexer

# 用幾個 bytes 代替真正的二進位文件；測試以 stub 取代解析，不會真的解析內容。
PDF_BYTES = b"%PDF-1.4 fake pdf body"

# 替身索引器固定回傳的 chunk 數，用來斷言狀態更新。
STUB_NUM_CHUNKS = 7


@pytest.fixture
def store(tmp_path):
    """以暫存目錄為後端的隔離 DocumentStore。"""
    return DocumentStore(tmp_path / "uploads")


@pytest.fixture
def calls():
    """記錄替身索引器被呼叫的參數，供斷言檢查。"""
    return []


@pytest.fixture
def client(store, calls):
    """TestClient：將 document store 與索引器都覆寫為測試用替身。"""

    def fake_indexer(path, document_id, filename, content_type):
        # 不跑 Docling，只記錄呼叫並回傳固定的 chunk 數。
        calls.append((path, document_id, filename, content_type))
        return STUB_NUM_CHUNKS

    app.dependency_overrides[get_document_store] = lambda: store
    app.dependency_overrides[get_indexer] = lambda: fake_indexer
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
    assert body["document_id"]
    assert body["uploaded_at"]


def test_upload_triggers_indexing(client, calls):
    """上傳後應觸發索引：狀態變 indexed、回報 chunk 數、索引器確實被呼叫。"""
    body = client.post(
        "/documents",
        files={"file": ("report.pdf", PDF_BYTES, "application/pdf")},
    ).json()

    assert body["status"] == "indexed"
    assert body["num_chunks"] == STUB_NUM_CHUNKS
    # 索引器被呼叫一次，且帶的是該文件的 id / filename。
    assert len(calls) == 1
    _path, document_id, filename, _ctype = calls[0]
    assert document_id == body["document_id"]
    assert filename == "report.pdf"


def test_upload_marks_failed_when_indexing_errors(store):
    """索引失敗時應回 500，並把文件標記為 failed（檔案仍保留）。"""

    def boom(*_args, **_kwargs):
        raise RuntimeError("docling exploded")

    app.dependency_overrides[get_document_store] = lambda: store
    app.dependency_overrides[get_indexer] = lambda: boom
    try:
        with TestClient(app) as client:
            response = client.post(
                "/documents",
                files={"file": ("bad.pdf", PDF_BYTES, "application/pdf")},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert "Indexing failed" in response.json()["detail"]
    # 檔案仍登錄在目錄中，但狀態為 failed。
    docs = store.list()
    assert len(docs) == 1
    assert docs[0].status == "failed"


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
