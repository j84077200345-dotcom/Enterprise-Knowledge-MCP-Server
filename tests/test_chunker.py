"""Step 5 測試：具中繼資料的切塊（metadata-aware chunking）。"""

from __future__ import annotations

from app.models import ParsedDocument, ParsedElement
from app.services.chunker import chunk_document


def _doc(elements: list[ParsedElement]) -> ParsedDocument:
    return ParsedDocument(
        document_id="doc1",
        filename="f.pptx",
        content_type="x",
        num_elements=len(elements),
        elements=elements,
    )


def _el(text, etype="text", page=None, slide=None) -> ParsedElement:
    return ParsedElement(
        element_type=etype, text=text, page_number=page, slide_number=slide
    )


def test_section_groups_into_single_text_chunk():
    doc = _doc(
        [
            _el("KPI Section", "section_header", page=1),
            _el("First paragraph.", "text", page=1),
            _el("Second bullet.", "list_item", page=1),
        ]
    )
    chunks = chunk_document(doc)
    assert len(chunks) == 1
    c = chunks[0]
    assert c.chunk_type == "text"
    assert c.section_title == "KPI Section"
    assert "First paragraph." in c.content and "Second bullet." in c.content
    assert c.page_number == 1


def test_table_is_standalone_chunk():
    md = "| A | B |\n|---|---|\n| 1 | 2 |"
    doc = _doc([_el("Heading", "section_header", page=2), _el(md, "table", page=2)])
    chunks = chunk_document(doc)
    table_chunks = [c for c in chunks if c.chunk_type == "table"]
    assert len(table_chunks) == 1
    assert table_chunks[0].content == md
    # 表格 chunk 會保留 section 標題作為上下文
    assert table_chunks[0].section_title == "Heading"
    assert table_chunks[0].page_number == 2


def test_figure_is_standalone_chunk():
    doc = _doc([_el("agentic loop diagram text", "picture", slide=3)])
    chunks = chunk_document(doc)
    assert len(chunks) == 1
    assert chunks[0].chunk_type == "figure"
    assert chunks[0].slide_number == 3


def test_page_change_starts_new_chunk():
    doc = _doc(
        [
            _el("Para on page 1", "text", page=1),
            _el("Para on page 2", "text", page=2),
        ]
    )
    chunks = chunk_document(doc)
    assert len(chunks) == 2
    assert chunks[0].page_number == 1
    assert chunks[1].page_number == 2


def test_slide_change_starts_new_chunk():
    doc = _doc(
        [
            _el("Slide 1 body", "text", slide=1),
            _el("Slide 2 body", "text", slide=2),
        ]
    )
    chunks = chunk_document(doc)
    assert [c.slide_number for c in chunks] == [1, 2]


def test_oversized_section_splits_on_element_boundary():
    # max_chars 設很小；三個段落各自都能維持完整不被切。
    p1, p2, p3 = "AAAA", "BBBB", "CCCC"
    doc = _doc(
        [
            _el("Big Section", "section_header", page=1),
            _el(p1, "text", page=1),
            _el(p2, "text", page=1),
            _el(p3, "text", page=1),
        ]
    )
    chunks = chunk_document(doc, max_chars=10)
    # 每個段落都完整出現在恰好一個 chunk 中（絕不會從元素中間切）。
    joined = "\n".join(c.content for c in chunks)
    assert joined.count(p1) == 1 and joined.count(p2) == 1 and joined.count(p3) == 1
    assert len(chunks) >= 2
    # 延續的 chunk 會保留 section 標題
    assert all(c.section_title == "Big Section" for c in chunks)


def test_chunk_ids_are_unique_and_reproducible():
    doc = _doc(
        [
            _el("Intro", "text", page=1),
            _el("Body two", "text", page=2),
        ]
    )
    ids = [c.chunk_id for c in chunk_document(doc)]
    assert ids == ["doc1-0000", "doc1-0001"]
    assert len(set(ids)) == len(ids)


def test_metadata_fields_present_on_every_chunk():
    md = "| A |\n|---|\n| 1 |"
    doc = _doc(
        [
            _el("Title", "section_header", slide=5),
            _el("Body", "text", slide=5),
            _el(md, "table", slide=5),
        ]
    )
    for c in chunk_document(doc):
        assert c.document_id == "doc1"
        assert c.filename == "f.pptx"
        assert c.chunk_id
        assert c.chunk_type in {"text", "table", "figure"}
        assert c.content
        assert c.slide_number == 5
