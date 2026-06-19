"""Step 8 測試：MCP 工具。

工具函式透過模組層級的 getter 讀取單例的 vector store / retriever；
我們用 monkeypatch 把這些 getter 指向隔離的暫存索引。
"""

from __future__ import annotations

import asyncio

import pytest

import app.mcp_server as mcp_server
from app.models import Chunk
from app.services.embedder import get_embedder
from app.services.retriever import HybridRetriever
from app.services.vector_store import VectorStore
from fastmcp.exceptions import ToolError


def _chunk(cid, content, *, doc, filename, page=None, slide=None, ctype="text", section=None):
    return Chunk(
        chunk_id=cid,
        document_id=doc,
        filename=filename,
        page_number=page,
        slide_number=slide,
        chunk_type=ctype,
        content=content,
        section_title=section,
    )


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    vs = VectorStore(
        persist_dir=str(tmp_path_factory.mktemp("chroma_tools")),
        collection_name="tools",
        embedder=get_embedder(),
    )
    vs.index_chunks(
        [
            _chunk("docA-0", "The yield improvement plan targets 98% wafer yield.",
                   doc="docA", filename="report.pdf", page=1, section="Yield"),
            _chunk("docA-1", "Cost reduction roadmap for the next quarter.",
                   doc="docA", filename="report.pdf", page=2, ctype="text"),
            _chunk("docB-0", "MCP 整合 Atlassian 生態系與 Jira。",
                   doc="docB", filename="deck.pptx", slide=3, ctype="figure"),
        ]
    )
    return vs


@pytest.fixture(scope="module")
def retriever(store):
    return HybridRetriever(store, dense_k=10, sparse_k=10)


@pytest.fixture(autouse=True)
def _wire(monkeypatch, store, retriever):
    # 將工具函式所讀取的 getter 改指向暫存的 store / retriever。
    monkeypatch.setattr(mcp_server, "get_vector_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_retriever", lambda: retriever)


def test_search_documents_returns_results_envelope():
    out = mcp_server.search_documents("yield improvement", top_k=3)
    assert "results" in out
    assert out["results"]
    top = out["results"][0]
    assert top["chunk_id"] == "docA-0"
    assert top["filename"] == "report.pdf"
    assert top["page_number"] == 1


def test_list_documents_aggregates_by_document():
    docs = mcp_server.list_documents()["documents"]
    by_id = {d["document_id"]: d for d in docs}
    assert set(by_id) == {"docA", "docB"}
    assert by_id["docA"]["num_chunks"] == 2
    assert by_id["docA"]["max_page"] == 2
    assert by_id["docB"]["chunk_types"] == {"figure": 1}
    assert by_id["docB"]["max_slide"] == 3


def test_get_document_returns_summary():
    summary = mcp_server.get_document("docA")
    assert summary["document_id"] == "docA"
    assert summary["filename"] == "report.pdf"
    assert summary["num_chunks"] == 2


def test_get_document_unknown_raises():
    with pytest.raises(ToolError):
        mcp_server.get_document("missing")


def test_get_chunk_returns_content_and_metadata():
    chunk = mcp_server.get_chunk("docA-0")
    assert chunk["chunk_id"] == "docA-0"
    assert "wafer yield" in chunk["content"]
    assert chunk["section_title"] == "Yield"
    assert "score" not in chunk  # 直接查找時不含分數


def test_get_chunk_unknown_raises():
    with pytest.raises(ToolError):
        mcp_server.get_chunk("nope")


def test_tools_are_registered_on_server():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    assert {"search_documents", "list_documents", "get_document", "get_chunk"} <= names
