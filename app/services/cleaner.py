"""清洗 pipeline（Step 4）。

接收解析器產出的 :class:`ParsedDocument`，在保留結構與來源資訊的前提下移除雜訊：

  * 正規化空白字元，
  * 移除空白／純空白的元素，
  * 移除在整份文件中重複出現的樣板 header/footer，
  * 移除「只有頁碼」的行，以及「只有符號、沒有實質內容」的段落。

標題、表格、圖片一律保留；每個被保留元素的 ``element_type``、
``page_number``、``slide_number`` 也都保留。
"""

from __future__ import annotations

import re
from collections import Counter

from app.config import get_settings
from app.models import ParsedDocument, ParsedElement

# 代表結構性標題的元素型別 — 不會因為太短而被捨棄，也不會被當成重複樣板。
HEADING_TYPES = {"title", "subtitle", "section_header", "heading"}

# 內容本質上就有意義的型別，無論文字外型如何都保留。
ALWAYS_KEEP_TYPES = {"table", "picture"}

_WHITESPACE = re.compile(r"\s+")

# 至少含一個「實質」字元：拉丁字母／數字，或 CJK 漢字。
_HAS_CONTENT = re.compile(r"[0-9A-Za-z一-鿿]")

# 整行只是頁碼標記的情形："12"、"1 / 10"、"Page 3"、"第 5 頁"。
_PAGE_NUMBER = re.compile(
    r"^(?:page|p\.?|第)?\s*\d+\s*(?:[/of\-–／]\s*\d+\s*)?[頁页]?$",
    re.IGNORECASE,
)


def _normalize(text: str, element_type: str) -> str:
    """壓縮空白字元。表格的 Markdown 會保留其列結構。"""
    if element_type == "table":
        lines = [line.rstrip() for line in text.splitlines()]
        return "\n".join(lines).strip()
    return _WHITESPACE.sub(" ", text).strip()


def _is_page_number(text: str) -> bool:
    return bool(_PAGE_NUMBER.match(text))


def clean_document(
    parsed: ParsedDocument,
    *,
    header_footer_threshold: int | None = None,
    min_chars: int | None = None,
) -> ParsedDocument:
    """回傳 ``parsed`` 清洗後的副本。"""
    settings = get_settings()
    if header_footer_threshold is None:
        header_footer_threshold = settings.clean_header_footer_threshold
    if min_chars is None:
        min_chars = settings.clean_min_chars

    # 第 1 遍：正規化空白字元。
    normalized = [
        element.model_copy(update={"text": _normalize(element.text, element.element_type)})
        for element in parsed.elements
    ]

    # 偵測樣板：達到（或超過）門檻而重複出現的 header/footer 文字。
    hf_counts = Counter(
        element.text
        for element in normalized
        if element.element_type in {"page_header", "page_footer"} and element.text
    )
    repeated_boilerplate = {
        text for text, count in hf_counts.items() if count >= header_footer_threshold
    }

    # 第 2 遍：套用各項移除規則。
    cleaned: list[ParsedElement] = []
    for element in normalized:
        text = element.text
        etype = element.element_type

        if not text:
            continue
        if etype in ALWAYS_KEEP_TYPES:
            # 表格／圖片一律保留。
            cleaned.append(element)
            continue
        if etype in {"page_header", "page_footer"} and text in repeated_boilerplate:
            # 移除重複出現的樣板 header/footer。
            continue
        if not _HAS_CONTENT.search(text):
            # 沒有任何實質字元（純符號）→ 捨棄。
            continue
        if etype not in HEADING_TYPES:
            # 非標題類才套用「頁碼行」與「最小字數」規則（避免誤刪短標題）。
            if _is_page_number(text):
                continue
            if len(text) < min_chars:
                continue
        cleaned.append(element)

    return ParsedDocument(
        document_id=parsed.document_id,
        filename=parsed.filename,
        content_type=parsed.content_type,
        num_elements=len(cleaned),
        elements=cleaned,
    )
