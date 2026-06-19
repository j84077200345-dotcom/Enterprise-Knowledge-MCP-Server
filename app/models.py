"""跨模組共用的 Pydantic 資料模型。

先引入文件層級的 metadata 模型；Chunk 層級的模型於後續
（metadata-aware chunking，具備中繼資料的切塊）加入。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

# 支援的來源格式（見 CLAUDE.md：DOCX / PDF / PPTX）。
# 將小寫的副檔名對應到其標準 MIME type。
ALLOWED_EXTENSIONS: dict[str, str] = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


class Document(BaseModel):
    """已匯入來源文件的中繼資料（metadata）。

    ``status`` 追蹤文件在 pipeline 中的狀態：
    ``uploaded`` -> ``parsed`` -> ``indexed``（由後續步驟更新）。
    """

    document_id: str = Field(..., description="伺服器產生的唯一 id（uuid4 hex）。")
    filename: str = Field(..., description="上傳時的原始檔名。")
    content_type: str = Field(..., description="偵測到的來源檔 MIME type。")
    size_bytes: int = Field(..., ge=0, description="已儲存檔案的位元組大小。")
    status: str = Field(default="uploaded", description="Pipeline 狀態。")
    uploaded_at: str = Field(..., description="ISO-8601 UTC 上傳時間戳記。")
    num_chunks: int = Field(default=0, description="索引後產生的 chunk 數量（未索引為 0）。")


class ParsedElement(BaseModel):
    """解析器擷取出的單一結構性元素。

    ``element_type`` 對應 Docling 的文件標籤（例如 ``section_header``、
    ``text``、``list_item``、``table``、``picture``、``caption``、
    ``page_header``、``page_footer``），讓後續的清洗／切塊能依據文件結構與
    語意邊界進行判斷。
    """

    element_type: str = Field(..., description="元素的結構角色。")
    text: str = Field(..., description="文字內容（表格為 Markdown）。")
    page_number: int | None = Field(
        default=None, description="分頁格式（PDF/DOCX）的 1-based 頁碼。"
    )
    slide_number: int | None = Field(
        default=None, description="PPTX 的 1-based 投影片編號。"
    )


class ParsedDocument(BaseModel):
    """Docling 產出的結構化中間表示（intermediate representation）。"""

    document_id: str
    filename: str
    content_type: str
    num_elements: int = Field(..., ge=0)
    elements: list[ParsedElement]


class Chunk(BaseModel):
    """可被檢索、且帶有豐富中繼資料的文件單元。

    各欄位遵循 CLAUDE.md 的 metadata schema；``section_title`` 為額外帶上的
    檢索上下文，當 chunk 沒有所屬標題時為 ``None``。
    """

    chunk_id: str = Field(..., description="唯一且可重現的 id（``<document_id>-<seq>``）。")
    document_id: str
    filename: str
    page_number: int | None = None
    slide_number: int | None = None
    chunk_type: str = Field(..., description="text、table 或 figure 之一。")
    content: str
    section_title: str | None = Field(
        default=None, description="此 chunk 所屬的標題（若有）。"
    )


class DocumentSummary(BaseModel):
    """由已索引 chunk 彙整出的文件層級檢視。"""

    document_id: str
    filename: str
    num_chunks: int
    chunk_types: dict[str, int] = Field(default_factory=dict)
    max_page: int | None = None
    max_slide: int | None = None


class SearchResult(BaseModel):
    """檢索回傳、帶有分數的 chunk（稠密；之後再加上混合）。"""

    chunk_id: str
    score: float = Field(..., description="相關性分數（越高越相關）。")
    content: str
    document_id: str
    filename: str
    page_number: int | None = None
    slide_number: int | None = None
    chunk_type: str
    section_title: str | None = None
