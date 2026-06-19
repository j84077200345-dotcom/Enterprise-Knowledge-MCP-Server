"""具中繼資料的切塊（metadata-aware chunking，Step 5）。

將清洗後的 :class:`ParsedDocument` 沿著語意邊界轉成一串 :class:`Chunk`
（絕不以固定字數切割）：

  * 每個表格、每張圖各自成為獨立的 chunk；
  * 連續的 text/list 元素，會被歸入「最近一個標題」所開啟的 section；
  * 頁碼／投影片變動時一定另起新的 chunk；
  * 當某個 section 超過 ``chunk_max_chars`` 時才切分，但只在「完整元素之間」
    切（不會切到句子或表格列中間），且後續延續的 chunk 沿用相同的
    ``section_title``。

每個 chunk 都帶有 CLAUDE.md schema 要求的完整來源中繼資料
（document_id、filename、page_number、slide_number、chunk_type）。
"""

from __future__ import annotations

from app.config import get_settings
from app.models import Chunk, ParsedDocument
from app.services.cleaner import HEADING_TYPES


def chunk_document(parsed: ParsedDocument, max_chars: int | None = None) -> list[Chunk]:
    """將 ``parsed`` 沿語意邊界切成帶豐富中繼資料的 chunk。"""
    if max_chars is None:
        max_chars = get_settings().chunk_max_chars

    chunks: list[Chunk] = []
    seq = 0

    # 開放中的文字 section 緩衝區。
    buf: list[str] = []
    buf_page: int | None = None
    buf_slide: int | None = None
    section_title: str | None = None

    def make_id() -> str:
        # chunk id 格式：<document_id>-<4 位流水號>。
        return f"{parsed.document_id}-{seq:04d}"

    def emit(chunk_type: str, content: str, page, slide) -> None:
        # 產出一個 chunk 並推進流水號；內容為空則略過。
        nonlocal seq
        text = content.strip()
        if not text:
            return
        chunks.append(
            Chunk(
                chunk_id=make_id(),
                document_id=parsed.document_id,
                filename=parsed.filename,
                page_number=page,
                slide_number=slide,
                chunk_type=chunk_type,
                content=text,
                section_title=section_title,
            )
        )
        seq += 1

    def flush_text() -> None:
        # 把目前緩衝區的文字輸出成一個 text chunk，並清空緩衝區。
        nonlocal buf
        if buf:
            emit("text", "\n".join(buf), buf_page, buf_slide)
            buf = []

    for element in parsed.elements:
        etype = element.element_type

        # 表格與圖片是獨立、自成一體的 chunk。
        if etype == "table" or etype == "picture":
            flush_text()
            emit(
                "table" if etype == "table" else "figure",
                element.text,
                element.page_number,
                element.slide_number,
            )
            continue

        # 遇到標題即開啟一個新的 section。
        if etype in HEADING_TYPES:
            flush_text()
            section_title = element.text
            buf_page, buf_slide = element.page_number, element.slide_number
            buf = [element.text]
            continue

        # 內文：頁碼／投影片變動時切斷。
        if buf and (element.page_number, element.slide_number) != (buf_page, buf_slide):
            flush_text()
        if not buf:
            buf_page, buf_slide = element.page_number, element.slide_number

        # 依大小切斷，但只在「完整元素之間」切。
        current_len = sum(len(t) for t in buf)
        if buf and current_len + len(element.text) > max_chars:
            flush_text()
            buf_page, buf_slide = element.page_number, element.slide_number

        buf.append(element.text)

    # 收尾：輸出最後殘留在緩衝區的文字。
    flush_text()
    return chunks
