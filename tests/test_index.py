"""Step 6 測試：Chroma 稠密索引。

首次執行會下載 BGE 模型（之後會快取）。使用隔離的暫存 persist 目錄，
不會動到正式索引。
"""

from __future__ import annotations

import pytest

from app.models import Chunk
from app.services.embedder import get_embedder
from app.services.vector_store import VectorStore

pytest.importorskip("chromadb")
pytest.importorskip("sentence_transformers")


def _chunk(chunk_id, content, *, doc="docA", page=None, slide=None, ctype="text", section=None):
    return Chunk(
        chunk_id=chunk_id,
        document_id=doc,
        filename="f.pdf",
        page_number=page,
        slide_number=slide,
        chunk_type=ctype,
        content=content,
        section_title=section,
    )


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    persist = tmp_path_factory.mktemp("chroma")
    vs = VectorStore(
        persist_dir=str(persist),
        collection_name="test_collection",
        embedder=get_embedder(),
    )
    vs.index_chunks(
        [
            _chunk("docA-0", "The yield improvement plan targets a 98% wafer yield.", page=1, section="Yield"),
            _chunk("docA-1", "The cat sat quietly on the warm mat.", page=2),
            _chunk("docA-2", "Quarterly revenue grew by twenty percent.", slide=3, ctype="text"),
            _chunk("docB-0", "Unrelated content from another document.", doc="docB"),
        ]
    )
    return vs


def test_count_reflects_indexed_chunks(store):
    assert store.count() == 4


def test_search_returns_most_relevant_chunk(store):
    results = store.search("yield improvement plan", top_k=3)
    assert results
    assert results[0].chunk_id == "docA-0"
    # 結果依分數由高到低排序
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_search_result_carries_metadata(store):
    top = store.search("yield improvement plan", top_k=1)[0]
    assert top.document_id == "docA"
    assert top.filename == "f.pdf"
    assert top.page_number == 1
    assert top.section_title == "Yield"
    assert top.chunk_type == "text"


def test_get_by_chunk_id(store):
    got = store.get("docA-2")
    assert got is not None
    assert got.slide_number == 3
    assert "revenue" in got.content.lower()


def test_get_unknown_returns_none(store):
    assert store.get("nope") is None


def test_none_metadata_does_not_break_indexing(store):
    # docA-1 沒有 slide/section；確認帶 None 也能正確來回（round-trip）。
    got = store.get("docA-1")
    assert got is not None
    assert got.slide_number is None
    assert got.section_title is None


def test_delete_document_removes_only_that_doc(store):
    before = store.count()
    store.delete_document("docB")
    assert store.count() == before - 1
    assert store.get("docB-0") is None
    # docA 的 chunk 仍然保留
    assert store.get("docA-0") is not None
