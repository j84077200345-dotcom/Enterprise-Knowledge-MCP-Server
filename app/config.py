"""應用程式設定。

設定值會從環境變數（以及選用的 ``.env`` 檔）載入。
完整可辨識的變數清單請見 ``.env.example``。
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中管理的應用程式設定。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 應用程式基本設定
    app_name: str = "Enterprise Knowledge MCP Server"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    # 文件上傳 / 儲存（Step 2）
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 50

    # 解析（Step 3）— 對嵌入圖片做 OCR 取出文字（較慢，但圖片型投影片需要，
    # 因為這類投影片的內容是放在圖片裡的）。
    ocr_images: bool = True

    # 清洗（Step 4）
    # 同一段 header/footer 文字若重複出現在至少這麼多個元素上，
    # 即視為樣板文字（boilerplate）並移除。
    clean_header_footer_threshold: int = 2
    # 非標題類文字元素要保留所需的最小字元數。
    clean_min_chars: int = 2

    # 切塊（Step 5）— 單一文字 chunk 大小的軟上限。Section 只會在
    # 元素邊界切分（絕不從元素中間／固定字數切）。
    chunk_max_chars: int = 1200

    # Chroma（Step 6 起使用）— 內嵌式持久化模式，不需獨立服務
    chroma_persist_dir: str = "./chroma_storage"
    chroma_collection: str = "enterprise_knowledge"

    # Embedding（Step 6）— 透過 sentence-transformers 產生 BGE 稠密向量。
    # 預設為多語的 BGE-M3（對中英混雜處理良好）。若只需英文且要更輕量，
    # 可改用 "BAAI/bge-small-en-v1.5"，並搭配非對稱檢索指示語
    # （見 embedding_query_instruction）。
    embedding_model: str = "BAAI/bge-m3"
    embedding_batch_size: int = 16
    # 只會加在「查詢（query）」前面。BGE-M3 不需要指示語；bge-*-v1.5 系列的
    # 英文模型則需要（"Represent this sentence for searching relevant passages: "）。
    embedding_query_instruction: str = ""

    # 混合檢索（Step 7）— 稠密（BGE）+ 稀疏（BM25），以 RRF 融合。
    retrieval_dense_k: int = 20
    retrieval_sparse_k: int = 20
    rrf_k: int = 60


@lru_cache
def get_settings() -> Settings:
    """回傳已快取的 ``Settings`` 實例。"""
    return Settings()
