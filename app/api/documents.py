"""文件管理 REST 端點（上傳 + 目錄；上傳即自動索引）。

上傳會在同一進程內直接觸發完整 pipeline（解析 -> 清洗 -> 切塊 -> 索引），
因此文件上傳後 MCP 的搜尋立即可用，不需要重啟 server。同一份目錄也會透過
MCP 工具對外揭露。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.models import ALLOWED_EXTENSIONS, Document
from app.services.document_store import DocumentStore, get_document_store
from app.services.pipeline import get_indexer

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=Document, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    store: DocumentStore = Depends(get_document_store),
    indexer: Callable[..., int] = Depends(get_indexer),
) -> Document:
    """上傳一個 DOCX / PDF / PPTX 檔案，並立即解析、索引進知識庫。"""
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
    document = store.save(filename=file.filename, content_type=content_type, data=data)

    # 立即觸發 pipeline。Docling 解析／OCR／embedding 屬於耗時的同步工作，
    # 透過 thread pool 執行以免阻塞 async event loop。
    stored_path = store.path_for(document.document_id)
    try:
        num_chunks = await run_in_threadpool(
            indexer,
            str(stored_path),
            document.document_id,
            document.filename,
            document.content_type,
        )
    except Exception as exc:  # 索引失敗：保留已上傳檔案，但標記為 failed
        store.mark_failed(document.document_id)
        raise HTTPException(status_code=500, detail=f"Indexing failed: {exc}") from exc

    # 成功：更新狀態與 chunk 數，回傳最新的文件中繼資料。
    return store.mark_indexed(document.document_id, num_chunks)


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
