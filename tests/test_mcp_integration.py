"""Step 10：端對端 MCP 整合測試。

不同於 ``test_mcp_tools`` / ``test_mcp_resources``（它們直接呼叫工具函式），
本測試走的是真實 client 會經過的完整路徑：

    Client  ->  MCP Server (JSON-RPC)  ->  Tool / Resource  ->  Result

它使用 FastMCP 的 in-memory transport（``Client(mcp)``），因此工具是經由真正的
MCP 協定被呼叫 — 工具探索（discovery）、輸入 schema、結構化輸出的序列化、以及
resource URI 都會被一併驗證。

單例的 store/retriever getter 會被 monkeypatch 指向隔離的暫存 Chroma 索引
（與單元測試相同作法），使整套測試自給自足（hermetic）。非同步的 client 呼叫
以 ``asyncio.run`` 驅動，以符合整個 codebase 的風格，並避免硬性依賴某個
async pytest 外掛。
"""

from __future__ import annotations

import asyncio
import json

import pytest
from fastmcp import Client

import app.mcp_server as mcp_server
from app.models import Chunk
from app.services.embedder import get_embedder
from app.services.retriever import HybridRetriever
from app.services.vector_store import VectorStore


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
        persist_dir=str(tmp_path_factory.mktemp("chroma_integration")),
        collection_name="integration",
        embedder=get_embedder(),
    )
    vs.index_chunks(
        [
            _chunk("docA-0", "The yield improvement plan targets 98% wafer yield.",
                   doc="docA", filename="report.pdf", page=1, section="Yield"),
            _chunk("docA-1", "KPI table: revenue, gross margin and EPS for Q4.",
                   doc="docA", filename="report.pdf", page=2, ctype="table", section="KPI"),
            _chunk("docB-0", "MCP 整合 Claude Code 與 Atlassian 生態系。",
                   doc="docB", filename="deck.pptx", slide=5, ctype="text"),
        ]
    )
    return vs


@pytest.fixture(scope="module")
def retriever(store):
    return HybridRetriever(store, dense_k=10, sparse_k=10)


@pytest.fixture(autouse=True)
def _wire(monkeypatch, store, retriever):
    # 已註冊的 tool/resource 函式會在呼叫當下解析這些 getter。
    monkeypatch.setattr(mcp_server, "get_vector_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_retriever", lambda: retriever)


def _resource_payload(result) -> dict:
    """把 ``read_resource`` 結果的 JSON 內容解碼成 dict。"""
    contents = getattr(result, "contents", result)
    return json.loads(contents[0].text)


def test_client_lists_registered_tools():
    async def run():
        async with Client(mcp_server.mcp) as client:
            return await client.list_tools()

    names = {t.name for t in asyncio.run(run())}
    assert {"search_documents", "list_documents", "get_document", "get_chunk"} <= names


def test_search_documents_over_protocol_returns_relevant_chunk():
    async def run():
        async with Client(mcp_server.mcp) as client:
            return await client.call_tool("search_documents", {"query": "yield improvement", "top_k": 3})

    payload = asyncio.run(run()).data  # 反序列化後的結構化輸出
    assert "results" in payload
    assert payload["results"], "expected at least one hit"
    top = payload["results"][0]
    assert top["chunk_id"] == "docA-0"
    assert top["filename"] == "report.pdf"
    assert top["page_number"] == 1


def test_list_and_get_document_over_protocol():
    async def run():
        async with Client(mcp_server.mcp) as client:
            listed = (await client.call_tool("list_documents", {})).data
            doc = (await client.call_tool("get_document", {"document_id": "docA"})).data
            return listed, doc

    listed, doc = asyncio.run(run())
    ids = {d["document_id"] for d in listed["documents"]}
    assert ids == {"docA", "docB"}
    assert doc["document_id"] == "docA"
    assert doc["num_chunks"] == 2


def test_get_chunk_over_protocol():
    async def run():
        async with Client(mcp_server.mcp) as client:
            return (await client.call_tool("get_chunk", {"chunk_id": "docB-0"})).data

    chunk = asyncio.run(run())
    assert chunk["chunk_id"] == "docB-0"
    assert chunk["slide_number"] == 5
    assert "score" not in chunk


def test_get_chunk_unknown_is_protocol_error():
    async def run():
        async with Client(mcp_server.mcp) as client:
            await client.call_tool("get_chunk", {"chunk_id": "does-not-exist"})

    with pytest.raises(Exception):  # 會以 MCP 工具錯誤的形式回報給 client
        asyncio.run(run())


def test_resources_over_protocol():
    async def run():
        async with Client(mcp_server.mcp) as client:
            all_docs = await client.read_resource("documents://all")
            one_doc = await client.read_resource("documents://docA")
            return all_docs, one_doc

    all_docs_res, one_doc_res = asyncio.run(run())
    all_docs = _resource_payload(all_docs_res)
    one_doc = _resource_payload(one_doc_res)

    assert {d["document_id"] for d in all_docs["documents"]} == {"docA", "docB"}
    assert one_doc["document"]["document_id"] == "docA"
    assert [c["chunk_id"] for c in one_doc["chunks"]] == ["docA-0", "docA-1"]
