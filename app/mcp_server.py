"""Remote MCP server（FastMCP）。

透過 MCP 對外提供知識庫能力：

  * ``search_documents`` — 混合（稠密 + BM25）chunk 搜尋，
  * ``list_documents``   — 已索引文件的目錄，
  * ``get_document``     — 文件層級的中繼資料，
  * ``get_chunk``        — 單一 chunk 的完整內容 + 中繼資料，
  * ``health``           — 存活檢查。

並提供 MCP resources（``documents://...``）以 URI 取用文件。
"""

from __future__ import annotations

import logging

from fastmcp import FastMCP
from fastmcp.exceptions import ResourceError, ToolError

from app.config import get_settings
from app.services.retriever import get_retriever
from app.services.vector_store import get_vector_store

settings = get_settings()
logger = logging.getLogger(__name__)

mcp: FastMCP = FastMCP(
    name=settings.app_name,
    instructions=(
        "Enterprise document knowledge base. Use the provided tools to search "
        "and retrieve chunks, documents, and metadata from ingested DOCX/PDF/PPTX "
        "files."
    ),
)


def search_documents(query: str, top_k: int = 5) -> dict:
    """在知識庫中搜尋最相關的 chunk。

    Args:
        query: 自然語言或關鍵字查詢（中文／英文）。
        top_k: 最多回傳的 chunk 數量。
    """
    # 記錄工具被呼叫（含查詢字串），供 server log 驗證使用。
    logger.info("MCP tool invoked: search_documents | query=%r top_k=%d", query, top_k)
    results = get_retriever().search(query, top_k=top_k)
    # 記錄取回了哪些 chunk（含 chunk_id 清單）。
    logger.info(
        "search_documents retrieved %d chunk(s): %s",
        len(results),
        [r.chunk_id for r in results],
    )
    return {"results": [r.model_dump() for r in results]}


def list_documents() -> dict:
    """列出知識庫中目前已索引的所有文件。"""
    documents = get_vector_store().list_documents()
    return {"documents": [d.model_dump() for d in documents]}


def get_document(document_id: str) -> dict:
    """回傳文件層級的中繼資料（chunk 數量、頁碼／投影片範圍）。"""
    summary = get_vector_store().get_document_summary(document_id)
    if summary is None:
        raise ToolError(f"Document '{document_id}' not found.")
    return summary.model_dump()


def get_chunk(chunk_id: str) -> dict:
    """依 id 回傳單一 chunk 的完整內容與中繼資料。"""
    chunk = get_vector_store().get(chunk_id)
    if chunk is None:
        raise ToolError(f"Chunk '{chunk_id}' not found.")
    return chunk.model_dump(exclude={"score"})


def health() -> dict[str, str]:
    """回傳 server 的存活資訊。"""
    return {"status": "ok", "service": settings.app_name}


# 將上述純函式註冊為 MCP 工具（具副作用；函式名稱仍可直接呼叫，方便測試）。
for _tool in (search_documents, list_documents, get_document, get_chunk, health):
    mcp.tool(_tool)


# --- MCP resources -----------------------------------------------------------


def resource_all_documents() -> dict:
    """Resource ``documents://all`` — 所有已索引文件的完整目錄。"""
    documents = get_vector_store().list_documents()
    return {"documents": [d.model_dump() for d in documents]}


def resource_get_document(document_id: str) -> dict:
    """Resource ``documents://{document_id}`` — 單一文件及其所有 chunk。"""
    store = get_vector_store()
    summary = store.get_document_summary(document_id)
    if summary is None:
        raise ResourceError(f"Document '{document_id}' not found.")
    chunks = store.get_document_chunks(document_id)
    return {
        "document": summary.model_dump(),
        "chunks": [c.model_dump(exclude={"score"}) for c in chunks],
    }


# 註冊 resources（具副作用；函式名稱仍可直接呼叫，方便測試）。
mcp.resource("documents://all")(resource_all_documents)
mcp.resource("documents://{document_id}")(resource_get_document)
