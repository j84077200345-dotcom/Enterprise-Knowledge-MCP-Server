"""文件匯入 pipeline（共用流程）。

把「解析 -> 清洗 -> 切塊 -> embedding -> 索引」這條完整流程集中在一處，
讓 HTTP 上傳端點與開發腳本（scripts/ingest_file.py）共用同一份邏輯，避免重複。

因為使用的是與 MCP 工具相同的 ``get_vector_store()`` / ``get_retriever()``
單例（同一進程），索引完成後 MCP 的搜尋會立即看到新資料，不需要重啟 server。
"""

from __future__ import annotations

from pathlib import Path

from app.services.chunker import chunk_document
from app.services.cleaner import clean_document
from app.services.parser import DoclingParser, get_parser
from app.services.retriever import HybridRetriever, get_retriever
from app.services.vector_store import VectorStore, get_vector_store


def index_document(
    path: str | Path,
    document_id: str,
    filename: str,
    content_type: str,
    *,
    parser: DoclingParser | None = None,
    vector_store: VectorStore | None = None,
    retriever: HybridRetriever | None = None,
) -> int:
    """對單一檔案跑完整 pipeline 並寫入索引，回傳索引的 chunk 數量。

    Args:
        path: 已儲存的來源檔路徑。
        document_id: 此文件的 id（chunk id 會以它為前綴）。
        filename: 原始檔名（用來判斷 PPTX 等格式）。
        content_type: 來源檔 MIME type。
        parser/vector_store/retriever: 選填，預設使用應用程式的快取單例；
            傳入主要是為了測試時注入替身（mock）。

    這是同步且可能較耗時的操作（Docling 解析、OCR、embedding），呼叫端若在
    async 環境中，應透過 thread pool 執行以免阻塞 event loop。
    """
    parser = parser or get_parser()
    vector_store = vector_store or get_vector_store()
    retriever = retriever or get_retriever()

    # 解析 -> 清洗 -> 切塊
    parsed = parser.parse(
        path=path,
        document_id=document_id,
        filename=filename,
        content_type=content_type,
    )
    parsed = clean_document(parsed)
    chunks = chunk_document(parsed)

    # 產生 embedding 並寫入 Chroma
    num_indexed = vector_store.index_chunks(chunks)

    # 重建 BM25，讓稀疏檢索也涵蓋新文件（同進程，立即生效）
    retriever.refresh()

    return num_indexed


def get_indexer():
    """回傳索引用的可呼叫物件（FastAPI 依賴注入點）。

    端點透過 ``Depends(get_indexer)`` 取得它；測試可用
    ``app.dependency_overrides[get_indexer]`` 覆寫成替身，
    避免在單元測試中真的跑 Docling / 下載模型。
    """
    return index_document
