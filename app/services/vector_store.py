"""以 Chroma 為後端的稠密向量索引（Step 6）。

採用內嵌式、持久化的 Chroma（不需獨立服務）。Chunk 會以 BGE 模型產生向量，
並連同完整來源中繼資料一起 upsert。Step 7 在此處的稠密 ``search`` 之上再加上
BM25 + 融合（fusion）。

Chroma 的 metadata 值必須是純量（str/int/float/bool）且不可為 null，因此
``None`` 欄位（例如缺少投影片編號）會被略過而非存入。
"""

from __future__ import annotations

from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings
from app.models import Chunk, DocumentSummary, SearchResult
from app.services.embedder import Embedder, get_embedder


def _summarize(metadatas: list[dict]) -> dict[str, DocumentSummary]:
    """將 chunk 的中繼資料彙整成「每份文件」的摘要。"""
    groups: dict[str, dict] = {}
    for md in metadatas:
        md = md or {}
        doc_id = md.get("document_id", "")
        group = groups.setdefault(
            doc_id,
            {"filename": md.get("filename", ""), "num": 0, "types": {}, "page": None, "slide": None},
        )
        group["num"] += 1
        ctype = md.get("chunk_type", "text")
        group["types"][ctype] = group["types"].get(ctype, 0) + 1
        # 取頁碼／投影片的最大值，作為該文件的範圍上界。
        page = md.get("page_number")
        if page is not None:
            group["page"] = max(group["page"] or 0, page)
        slide = md.get("slide_number")
        if slide is not None:
            group["slide"] = max(group["slide"] or 0, slide)
    return {
        doc_id: DocumentSummary(
            document_id=doc_id,
            filename=g["filename"],
            num_chunks=g["num"],
            chunk_types=g["types"],
            max_page=g["page"],
            max_slide=g["slide"],
        )
        for doc_id, g in groups.items()
    }


def _embedding_text(chunk: Chunk) -> str:
    """餵給 embedder 的文字：用 section 標題替內文補上上下文。"""
    if chunk.section_title and chunk.section_title not in chunk.content:
        return f"{chunk.section_title}\n{chunk.content}"
    return chunk.content


def _metadata(chunk: Chunk) -> dict:
    # 組出要存進 Chroma 的 metadata；None 欄位一律省略（Chroma 不接受 null）。
    md: dict[str, str | int] = {
        "document_id": chunk.document_id,
        "filename": chunk.filename,
        "chunk_type": chunk.chunk_type,
    }
    if chunk.page_number is not None:
        md["page_number"] = chunk.page_number
    if chunk.slide_number is not None:
        md["slide_number"] = chunk.slide_number
    if chunk.section_title:
        md["section_title"] = chunk.section_title
    return md


class VectorStore:
    """對文件 chunk 建立的持久化稠密索引。"""

    def __init__(self, persist_dir: str, collection_name: str, embedder: Embedder) -> None:
        self._embedder = embedder
        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        # 以 cosine 距離建立（或取得）collection。
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def index_chunks(self, chunks: list[Chunk]) -> int:
        """對 chunk 產生向量並 upsert。回傳索引的數量。"""
        if not chunks:
            return 0
        embeddings = self._embedder.encode_passages([_embedding_text(c) for c in chunks])
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            embeddings=embeddings,
            documents=[c.content for c in chunks],
            metadatas=[_metadata(c) for c in chunks],
        )
        return len(chunks)

    def count(self) -> int:
        return self._collection.count()

    def get(self, chunk_id: str) -> SearchResult | None:
        """依 id 取得單一 chunk（精確查找，score 固定為 1.0）。"""
        result = self._collection.get(ids=[chunk_id], include=["documents", "metadatas"])
        if not result["ids"]:
            return None
        return self._to_result(
            chunk_id=result["ids"][0],
            document=result["documents"][0],
            metadata=result["metadatas"][0],
            score=1.0,
        )

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """稠密相似度搜尋。"""
        if self.count() == 0:
            return []
        query_embedding = self._embedder.encode_query(query)
        res = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.count()),
            include=["documents", "metadatas", "distances"],
        )
        results: list[SearchResult] = []
        for chunk_id, document, metadata, distance in zip(
            res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            # cosine 距離 -> 相似度
            results.append(
                self._to_result(chunk_id, document, metadata, score=1.0 - distance)
            )
        return results

    def all_documents(self) -> list[SearchResult]:
        """回傳所有已存的 chunk（用於建立 BM25 語料庫）。"""
        result = self._collection.get(include=["documents", "metadatas"])
        return [
            self._to_result(chunk_id, document, metadata, score=0.0)
            for chunk_id, document, metadata in zip(
                result["ids"], result["documents"], result["metadatas"]
            )
        ]

    def list_documents(self) -> list[DocumentSummary]:
        """將所有已索引 chunk 彙整成每份文件的摘要。"""
        result = self._collection.get(include=["metadatas"])
        return list(_summarize(result["metadatas"]).values())

    def get_document_summary(self, document_id: str) -> DocumentSummary | None:
        """回傳單一文件的摘要；若該文件沒有任何 chunk 則回傳 None。"""
        result = self._collection.get(
            where={"document_id": document_id}, include=["metadatas"]
        )
        summaries = _summarize(result["metadatas"])
        return summaries.get(document_id)

    def get_document_chunks(self, document_id: str) -> list[SearchResult]:
        """回傳某文件的所有 chunk，依 chunk id 排序。"""
        result = self._collection.get(
            where={"document_id": document_id}, include=["documents", "metadatas"]
        )
        chunks = [
            self._to_result(chunk_id, document, metadata, score=0.0)
            for chunk_id, document, metadata in zip(
                result["ids"], result["documents"], result["metadatas"]
            )
        ]
        return sorted(chunks, key=lambda r: r.chunk_id)

    def delete_document(self, document_id: str) -> None:
        self._collection.delete(where={"document_id": document_id})

    @staticmethod
    def _to_result(chunk_id, document, metadata, score: float) -> SearchResult:
        # 將 Chroma 回傳的原始欄位組裝回我們的 SearchResult 模型。
        metadata = metadata or {}
        return SearchResult(
            chunk_id=chunk_id,
            score=score,
            content=document or "",
            document_id=metadata.get("document_id", ""),
            filename=metadata.get("filename", ""),
            page_number=metadata.get("page_number"),
            slide_number=metadata.get("slide_number"),
            chunk_type=metadata.get("chunk_type", "text"),
            section_title=metadata.get("section_title"),
        )


@lru_cache
def get_vector_store() -> VectorStore:
    """回傳應用程式已快取的 vector store。"""
    settings = get_settings()
    return VectorStore(
        persist_dir=settings.chroma_persist_dir,
        collection_name=settings.chroma_collection,
        embedder=get_embedder(),
    )
