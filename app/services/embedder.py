"""透過 BGE 模型產生稠密向量（dense embeddings，Step 6）。

包裝 ``sentence-transformers``，讓應用程式其餘部分只需依賴
``encode_passages`` / ``encode_query`` 這個小介面。Embedding 會做 L2 正規化，
使 Chroma 中的 cosine 相似度等同於內積。模型採延遲載入（首次呼叫時若未快取
則會下載權重）。
"""

from __future__ import annotations

import logging
from functools import lru_cache

from app.config import get_settings

logger = logging.getLogger(__name__)


class Embedder:
    """延遲載入的 BGE embedder。"""

    def __init__(
        self,
        model_name: str,
        batch_size: int = 32,
        query_instruction: str = "",
    ) -> None:
        self._model_name = model_name
        self._batch_size = batch_size
        self._query_instruction = query_instruction
        self._model = None

    def _ensure_model(self):
        # 第一次用到才真正載入模型（避免 import 階段就吃掉記憶體／觸發下載）。
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model %s", self._model_name)
            self._model = SentenceTransformer(self._model_name)
        return self._model

    @property
    def dimension(self) -> int:
        # 向量維度（切換模型若維度不同，需先清空 Chroma 重新索引）。
        return self._ensure_model().get_sentence_embedding_dimension()

    def _encode(self, texts: list[str]) -> list[list[float]]:
        model = self._ensure_model()
        vectors = model.encode(
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=True,  # L2 正規化，使 cosine 等同內積
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def encode_passages(self, texts: list[str]) -> list[list[float]]:
        """為了索引而對文件／chunk 產生向量。"""
        return self._encode(texts)

    def encode_query(self, query: str) -> list[float]:
        """為搜尋查詢產生向量（加上 BGE 非對稱檢索的指示語）。"""
        return self._encode([self._query_instruction + query])[0]


@lru_cache
def get_embedder() -> Embedder:
    """回傳應用程式已快取的 embedder。"""
    settings = get_settings()
    return Embedder(
        model_name=settings.embedding_model,
        batch_size=settings.embedding_batch_size,
        query_instruction=settings.embedding_query_instruction,
    )
