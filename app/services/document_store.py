"""持久化文件儲存（document store）。

將上傳的來源檔案存到磁碟，並維護一份 JSON 登錄檔（registry）記錄文件中繼資料，
讓目錄在重啟後仍能保留。此登錄檔是唯一事實來源（single source of truth），
供後續步驟（解析、索引）以及 MCP 的 ``list_documents`` / ``get_document``
工具讀取。

磁碟上的配置（位於 ``upload_dir`` 之下）::

    <upload_dir>/
        registry.json                 # {document_id: Document, ...}
        <document_id>.pdf             # 已儲存的來源檔
        <document_id>.docx
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.models import Document


class DocumentStore:
    """以磁碟為後端、儲存來源文件與其中繼資料的儲存體。"""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)
        self._registry_path = self._root / "registry.json"
        self._lock = threading.Lock()
        self._documents: dict[str, Document] = self._load_registry()

    # --- 持久化輔助函式 -------------------------------------------------------

    def _load_registry(self) -> dict[str, Document]:
        # 啟動時從 registry.json 還原目錄；檔案不存在則視為空目錄。
        if not self._registry_path.exists():
            return {}
        raw = json.loads(self._registry_path.read_text(encoding="utf-8"))
        return {doc_id: Document(**meta) for doc_id, meta in raw.items()}

    def _flush_registry(self) -> None:
        # 將目前的目錄寫回磁碟（ensure_ascii=False 以保留中文檔名）。
        serialisable = {
            doc_id: doc.model_dump() for doc_id, doc in self._documents.items()
        }
        self._registry_path.write_text(
            json.dumps(serialisable, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # --- 對外 API ------------------------------------------------------------

    def save(self, filename: str, content_type: str, data: bytes) -> Document:
        """保存上傳的檔案並登錄其中繼資料。"""
        document_id = uuid.uuid4().hex
        ext = Path(filename).suffix.lower()
        stored_path = self._root / f"{document_id}{ext}"

        # 加鎖確保寫檔與更新登錄檔為原子操作（多執行緒上傳安全）。
        with self._lock:
            stored_path.write_bytes(data)
            document = Document(
                document_id=document_id,
                filename=filename,
                content_type=content_type,
                size_bytes=len(data),
                status="uploaded",
                uploaded_at=datetime.now(timezone.utc).isoformat(),
            )
            self._documents[document_id] = document
            self._flush_registry()

        return document

    def mark_indexed(self, document_id: str, num_chunks: int) -> Document | None:
        """將文件標記為已索引（``status="indexed"``）並記錄 chunk 數量。"""
        return self._update(document_id, status="indexed", num_chunks=num_chunks)

    def mark_failed(self, document_id: str) -> Document | None:
        """將文件標記為索引失敗（``status="failed"``）。"""
        return self._update(document_id, status="failed")

    def _update(self, document_id: str, **fields) -> Document | None:
        # 就地更新指定欄位並寫回 registry；未知 id 則回傳 None。
        with self._lock:
            document = self._documents.get(document_id)
            if document is None:
                return None
            updated = document.model_copy(update=fields)
            self._documents[document_id] = updated
            self._flush_registry()
            return updated

    def list(self) -> list[Document]:
        """回傳所有已登錄文件（最新上傳的在前）。"""
        return sorted(
            self._documents.values(),
            key=lambda d: d.uploaded_at,
            reverse=True,
        )

    def get(self, document_id: str) -> Document | None:
        """回傳 ``document_id`` 的中繼資料；未知則回傳 ``None``。"""
        return self._documents.get(document_id)

    def path_for(self, document_id: str) -> Path | None:
        """回傳 ``document_id`` 對應的已儲存檔案路徑（供解析器使用）。"""
        document = self._documents.get(document_id)
        if document is None:
            return None
        ext = Path(document.filename).suffix.lower()
        return self._root / f"{document_id}{ext}"


@lru_cache
def get_document_store() -> DocumentStore:
    """回傳應用程式已快取的 ``DocumentStore`` 實例。"""
    return DocumentStore(get_settings().upload_dir)
