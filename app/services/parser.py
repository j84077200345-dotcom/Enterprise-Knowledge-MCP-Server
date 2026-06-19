"""以 Docling 為基礎的文件解析器。

將已儲存的來源檔（DOCX/PDF/PPTX）轉換為 :class:`ParsedDocument` —
一個扁平、有序、且帶有頁碼／投影片來源資訊的結構性元素清單。如此可將
pipeline 的其餘部分與 Docling 的內部型別隔離，使清洗（Step 4）與切塊
（Step 5）只依賴我們自己的模型。

Docling 的 PPTX/DOCX（簡易）pipeline 不會對嵌入圖片做 OCR，因此內容藏在
圖片裡的圖（圖表、示意圖）原本會遺失。當 ``ocr_images`` 啟用時，解析器會對
每張圖片的嵌入點陣圖跑 RapidOCR，並把還原出的文字一併索引。
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import numpy as np
from docling.document_converter import DocumentConverter
from docling_core.types.doc import PictureItem, TableItem

from app.config import get_settings
from app.models import ParsedDocument, ParsedElement

logger = logging.getLogger(__name__)


def _label_of(item) -> str:
    """以純字串回傳 Docling 的標籤（例如 ``section_header``）。"""
    label = getattr(item, "label", None)
    if label is None:
        return type(item).__name__
    return getattr(label, "value", str(label))


def _page_no_of(item) -> int | None:
    """從元素的來源資訊（provenance）取出 1-based 頁碼（若有）。"""
    prov = getattr(item, "prov", None)
    if prov:
        return getattr(prov[0], "page_no", None)
    return None


class DoclingParser:
    """將來源文件解析為結構化中間表示的解析器。"""

    def __init__(self, ocr_images: bool = True) -> None:
        # converter 可跨多份文件重複使用；PDF 模型採延遲載入。
        self._converter = DocumentConverter()
        self._ocr_images = ocr_images
        self._ocr_engine = None
        self._ocr_loaded = False

    def parse(
        self,
        path: str | Path,
        document_id: str,
        filename: str,
        content_type: str,
    ) -> ParsedDocument:
        """將 ``path`` 解析為 :class:`ParsedDocument`。"""
        is_pptx = Path(filename).suffix.lower() == ".pptx"

        result = self._converter.convert(str(path))
        dl_doc = result.document

        # 依序走訪 Docling 文件中的每個元素，逐一轉成我們的 ParsedElement。
        elements: list[ParsedElement] = []
        for item, _level in dl_doc.iterate_items():
            element = self._to_element(item, dl_doc, is_pptx)
            if element is not None:
                elements.append(element)

        return ParsedDocument(
            document_id=document_id,
            filename=filename,
            content_type=content_type,
            num_elements=len(elements),
            elements=elements,
        )

    # --- 輔助函式 ------------------------------------------------------------

    def _to_element(self, item, dl_doc, is_pptx: bool) -> ParsedElement | None:
        """將單一 Docling item 對應為 ParsedElement；回傳 None 表示捨棄。"""
        label = _label_of(item)
        page_no = _page_no_of(item)

        if isinstance(item, TableItem):
            # 表格匯出為 Markdown，保留列／欄結構。
            text = item.export_to_markdown(dl_doc)
        elif isinstance(item, PictureItem):
            # 一律保留圖片；優先使用 caption + OCR 文字，
            # 若都沒有則用佔位符，至少把「圖片存在」（及其投影片）記錄下來。
            text = self._picture_text(item, dl_doc) or "[figure]"
        else:
            text = (getattr(item, "text", "") or "").strip()
            if not text:
                return None

        # PPTX 用 slide_number，其餘分頁格式用 page_number。
        page_number = None if is_pptx else page_no
        slide_number = page_no if is_pptx else None

        return ParsedElement(
            element_type=label,
            text=text,
            page_number=page_number,
            slide_number=slide_number,
        )

    def _picture_text(self, item: PictureItem, dl_doc) -> str:
        """結合圖片的 caption 與 OCR 文字（兩者皆可能為空）。"""
        parts: list[str] = []
        caption = self._caption_text(item, dl_doc)
        if caption:
            parts.append(caption)
        ocr_text = self._ocr_text(item, dl_doc)
        if ocr_text:
            parts.append(ocr_text)
        return "\n".join(parts).strip()

    @staticmethod
    def _caption_text(item: PictureItem, dl_doc) -> str:
        """盡力擷取圖片的 caption 文字（best-effort）。"""
        getter = getattr(item, "caption_text", None)
        if callable(getter):
            try:
                return (getter(dl_doc) or "").strip()
            except Exception:
                return ""
        return ""

    def _ocr_text(self, item: PictureItem, dl_doc) -> str:
        """對圖片的嵌入影像跑 OCR；回傳還原出的文字。"""
        engine = self._get_ocr_engine()
        if engine is None:
            return ""
        try:
            image = item.get_image(dl_doc)
            if image is None:
                return ""
            result = engine(np.array(image.convert("RGB")))
            texts = getattr(result, "txts", None)
            return " ".join(t for t in texts if t).strip() if texts else ""
        except Exception as exc:  # OCR 失敗絕不可中斷解析流程
            logger.warning("Picture OCR failed: %s", exc)
            return ""

    def _get_ocr_engine(self):
        """延遲建立 RapidOCR 引擎（首次使用時會下載模型）。"""
        if not self._ocr_images:
            return None
        if not self._ocr_loaded:
            self._ocr_loaded = True
            try:
                from rapidocr import RapidOCR

                self._ocr_engine = RapidOCR()
            except Exception as exc:
                logger.warning("OCR engine unavailable, skipping image OCR: %s", exc)
                self._ocr_engine = None
        return self._ocr_engine


@lru_cache
def get_parser() -> DoclingParser:
    """回傳應用程式已快取的解析器實例。"""
    return DoclingParser(ocr_images=get_settings().ocr_images)
