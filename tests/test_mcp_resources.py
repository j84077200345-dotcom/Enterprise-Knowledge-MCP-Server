"""Step 9 測試：MCP resources（documents://all、documents://{id}）。"""

from __future__ import annotations

import asyncio

import pytest

import app.mcp_server as mcp_server
from app.models import Chunk
from app.services.embedder import get_embedder
from app.services.vector_store import VectorStore
from fastmcp.exceptions import ResourceError


def _chunk(cid, content, *, doc, filename, page=None, slide=None, ctype="text"):
    return Chunk(
        chunk_id=cid,
        document_id=doc,
        filename=filename,
        page_number=page,
        slide_number=slide,
        chunk_type=ctype,
        content=content,
    )


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    vs = VectorStore(
        persist_dir=str(tmp_path_factory.mktemp("chroma_res")),
        collection_name="res",
        embedder=get_embedder(),
    )
    vs.index_chunks(
        [
            _chunk("docA-1", "Second chunk body.", doc="docA", filename="r.pdf", page=2),
            _chunk("docA-0", "First chunk body.", doc="docA", filename="r.pdf", page=1),
            _chunk("docB-0", "Other document.", doc="docB", filename="d.pptx", slide=1),
        ]
    )
    return vs


@pytest.fixture(autouse=True)
def _wire(monkeypatch, store):
    monkeypatch.setattr(mcp_server, "get_vector_store", lambda: store)


def test_all_documents_resource_lists_documents():
    out = mcp_server.resource_all_documents()
    ids = {d["document_id"] for d in out["documents"]}
    assert ids == {"docA", "docB"}


def test_get_document_resource_returns_summary_and_ordered_chunks():
    out = mcp_server.resource_get_document("docA")
    assert out["document"]["document_id"] == "docA"
    assert out["document"]["num_chunks"] == 2
    chunk_ids = [c["chunk_id"] for c in out["chunks"]]
    assert chunk_ids == ["docA-0", "docA-1"]  # 依 chunk id 排序
    assert "score" not in out["chunks"][0]


def test_get_document_resource_unknown_raises():
    with pytest.raises(ResourceError):
        mcp_server.resource_get_document("missing")


def test_resources_are_registered():
    resources = asyncio.run(mcp_server.mcp.list_resources())
    uris = {str(r.uri) for r in resources}
    assert "documents://all" in uris

    templates = asyncio.run(mcp_server.mcp.list_resource_templates())
    template_uris = {t.uri_template for t in templates}
    assert "documents://{document_id}" in template_uris
