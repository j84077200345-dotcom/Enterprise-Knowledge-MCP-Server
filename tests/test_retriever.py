"""Step 7 測試：混合檢索（dense + BM25 + RRF）。"""

from __future__ import annotations

import pytest

from app.models import Chunk
from app.services.embedder import get_embedder
from app.services.retriever import HybridRetriever, tokenize
from app.services.vector_store import VectorStore

pytest.importorskip("rank_bm25")


def _chunk(cid, content, *, doc="docA"):
    return Chunk(
        chunk_id=cid,
        document_id=doc,
        filename="f.pdf",
        chunk_type="text",
        content=content,
    )


@pytest.fixture(scope="module")
def retriever(tmp_path_factory):
    vs = VectorStore(
        persist_dir=str(tmp_path_factory.mktemp("chroma_hybrid")),
        collection_name="hybrid",
        embedder=get_embedder(),
    )
    vs.index_chunks(
        [
            _chunk("c0", "The yield improvement plan targets a 98% wafer yield."),
            _chunk("c1", "Configure the PreToolUse hook in the CLAUDE.md file."),
            _chunk("c2", "MCP 如何整合 Atlassian 生態系與 Jira 工作流程。"),
            _chunk("c3", "The cat sat quietly on the warm mat."),
        ]
    )
    return HybridRetriever(vs, dense_k=10, sparse_k=10)


def test_tokenize_handles_mixed_languages():
    toks = tokenize("MCP 整合 Atlassian 99")
    assert "mcp" in toks
    assert "atlassian" in toks
    assert "99" in toks
    # CJK 被拆成單一字元
    assert "整" in toks and "合" in toks


def test_bm25_finds_rare_exact_token(retriever):
    # "PreToolUse" 是罕見的精確識別字 — 詞彙比對應能讓 c1 浮現。
    results = retriever.search("PreToolUse", top_k=3)
    assert results
    assert results[0].chunk_id == "c1"


def test_chinese_keyword_match(retriever):
    results = retriever.search("Atlassian 生態系", top_k=3)
    assert any(r.chunk_id == "c2" for r in results)


def test_semantic_query_still_works(retriever):
    results = retriever.search("wafer yield improvement", top_k=3)
    assert results[0].chunk_id == "c0"


def test_results_sorted_by_descending_score(retriever):
    results = retriever.search("hook configuration", top_k=4)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_refresh_picks_up_new_chunks(retriever):
    # 加入一個帶有獨特詞彙 token 的 chunk，refresh 後再以 BM25 找到它。
    retriever._vs.index_chunks([_chunk("c4", "Zynqlebar is a unique nonsense token.")])
    retriever.refresh()
    results = retriever.search("Zynqlebar", top_k=3)
    assert results[0].chunk_id == "c4"
