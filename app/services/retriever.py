"""混合檢索（Hybrid retrieval，Step 7）。

結合稠密語意搜尋（Chroma 中的 BGE 向量）與稀疏詞彙搜尋（BM25），再以
Reciprocal Rank Fusion（RRF）融合兩者的排名。

稠密召回負責處理改寫／語意相似；BM25 負責處理精確詞與罕見 token（專有名詞、
像 ``CLAUDE.md`` 或 ``PreToolUse`` 這類識別字），這些往往是 embedding 會漏掉的。
tokenizer 同時保留拉丁文字與個別的 CJK 字，使中英混雜的內容兩種方式都查得到。

BM25 語料庫直接從 Chroma collection 讀取（唯一事實來源），並採延遲重建；
索引新文件後請呼叫 ``refresh()``。
"""

from __future__ import annotations

import re
from functools import lru_cache

from rank_bm25 import BM25Okapi

from app.config import get_settings
from app.models import SearchResult
from app.services.vector_store import VectorStore, get_vector_store

# 拉丁文字／數字「單字」，或單一 CJK 漢字。
_TOKEN = re.compile(r"[a-z0-9]+|[一-鿿]")


def tokenize(text: str) -> list[str]:
    """為 BM25 斷詞：小寫化的拉丁單字 + 個別 CJK 字。"""
    return _TOKEN.findall(text.lower())


class HybridRetriever:
    """以 RRF 融合「稠密 + BM25」的檢索器。"""

    def __init__(
        self,
        vector_store: VectorStore,
        dense_k: int = 20,
        sparse_k: int = 20,
        rrf_k: int = 60,
    ) -> None:
        self._vs = vector_store
        self._dense_k = dense_k
        self._sparse_k = sparse_k
        self._rrf_k = rrf_k

        # BM25 狀態（從 collection 延遲建立）。
        self._bm25: BM25Okapi | None = None
        self._ids: list[str] = []
        self._results_by_id: dict[str, SearchResult] = {}
        self._indexed_count: int = -1

    def refresh(self) -> None:
        """強制下一次搜尋時重建 BM25。"""
        self._bm25 = None
        self._indexed_count = -1

    def _ensure_bm25(self) -> None:
        # 從未建立，或 collection 大小有變（有新文件）時才重建。
        if self._bm25 is not None and self._vs.count() == self._indexed_count:
            return
        data = self._vs.all_documents()
        self._indexed_count = len(data)
        self._ids = [d.chunk_id for d in data]
        self._results_by_id = {d.chunk_id: d for d in data}
        corpus = [tokenize(d.content) for d in data]
        # BM25Okapi 需要非空語料庫；空集合的情況要特別防呆。
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def _bm25_rank(self, query: str, top_k: int) -> list[str]:
        self._ensure_bm25()
        if not self._bm25 or not self._ids:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        # 只取分數大於 0（確實命中詞彙）的前 top_k 個。
        return [self._ids[i] for i in ranked[:top_k] if scores[i] > 0]

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """回傳融合「稠密 + BM25」相關性後分數最高的前 top_k 個 chunk。"""
        dense = self._vs.search(query, top_k=self._dense_k)
        for r in dense:  # 讓稠密命中的結果也能在融合輸出時被查到
            self._results_by_id.setdefault(r.chunk_id, r)

        dense_ids = [r.chunk_id for r in dense]
        sparse_ids = self._bm25_rank(query, self._sparse_k)

        fused = self._reciprocal_rank_fusion([dense_ids, sparse_ids])

        results: list[SearchResult] = []
        for chunk_id, score in fused[:top_k]:
            base = self._results_by_id.get(chunk_id)
            if base is None:
                continue
            # 以融合後的 RRF 分數覆寫原本的分數。
            results.append(base.model_copy(update={"score": score}))
        return results

    def _reciprocal_rank_fusion(
        self, ranked_lists: list[list[str]]
    ) -> list[tuple[str, float]]:
        # RRF：每份排名清單對某 id 的貢獻為 1 / (rrf_k + 名次)，加總後排序。
        scores: dict[str, float] = {}
        for ids in ranked_lists:
            for rank, chunk_id in enumerate(ids):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (self._rrf_k + rank + 1)
        return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


@lru_cache
def get_retriever() -> HybridRetriever:
    """回傳應用程式已快取的混合檢索器。"""
    settings = get_settings()
    return HybridRetriever(
        vector_store=get_vector_store(),
        dense_k=settings.retrieval_dense_k,
        sparse_k=settings.retrieval_sparse_k,
        rrf_k=settings.rrf_k,
    )
