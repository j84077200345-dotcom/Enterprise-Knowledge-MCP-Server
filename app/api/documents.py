"""文件管理 REST 端點（Step 2：上傳 + 目錄）。

解析／索引不在此處範圍內 — 這些端點只負責匯入並登錄來源檔案。
同一份目錄會在 Step 8 透過 MCP 工具對外揭露。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import get_settings
from app.models import ALLOWED_EXTENSIONS, Document
from app.services.document_store import DocumentStore, get_document_store

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=Document, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    store: DocumentStore = Depends(get_document_store),
) -> Document:
    """上傳一個 DOCX / PDF / PPTX 檔案並登錄到目錄中。"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext or 'unknown'}'. Supported: {supported}.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {get_settings().max_upload_mb} MB limit.",
        )

    # 信任副檔名而非用戶端提供的 content type（後者並不可靠）；
    # 改用該副檔名對應的標準 MIME type。
    content_type = ALLOWED_EXTENSIONS[ext]
    return store.save(filename=file.filename, content_type=content_type, data=data)


@router.get("", response_model=list[Document])
async def list_documents(
    store: DocumentStore = Depends(get_document_store),
) -> list[Document]:
    """列出所有已匯入的文件（最新的在前）。"""
    return store.list()


@router.get("/{document_id}", response_model=Document)
async def get_document(
    document_id: str,
    store: DocumentStore = Depends(get_document_store),
) -> Document:
    """回傳單一文件的中繼資料。"""
    document = store.get(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    return document
