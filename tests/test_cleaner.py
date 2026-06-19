"""Step 4 測試：清洗 pipeline。"""

from __future__ import annotations

from app.models import ParsedDocument, ParsedElement
from app.services.cleaner import clean_document


def _doc(elements: list[ParsedElement]) -> ParsedDocument:
    return ParsedDocument(
        document_id="d1",
        filename="f.pdf",
        content_type="application/pdf",
        num_elements=len(elements),
        elements=elements,
    )


def _el(text, etype="text", page=None, slide=None) -> ParsedElement:
    return ParsedElement(
        element_type=etype, text=text, page_number=page, slide_number=slide
    )


def test_removes_repeated_header_and_footer():
    doc = _doc(
        [
            _el("ACME Confidential", "page_header", page=1),
            _el("Real content one", "text", page=1),
            _el("ACME Confidential", "page_header", page=2),
            _el("Real content two", "text", page=2),
            _el("© 2026 ACME", "page_footer", page=1),
            _el("© 2026 ACME", "page_footer", page=2),
        ]
    )
    cleaned = clean_document(doc)
    texts = [e.text for e in cleaned.elements]
    assert "ACME Confidential" not in texts
    assert "© 2026 ACME" not in texts
    assert texts == ["Real content one", "Real content two"]


def test_keeps_non_repeated_header():
    doc = _doc(
        [
            _el("Unique banner", "page_header", page=1),
            _el("Body", "text", page=1),
        ]
    )
    cleaned = clean_document(doc)
    assert "Unique banner" in [e.text for e in cleaned.elements]


def test_removes_empty_and_whitespace():
    doc = _doc([_el("   ", "text"), _el("\n\t", "text"), _el("keep me", "text")])
    cleaned = clean_document(doc)
    assert [e.text for e in cleaned.elements] == ["keep me"]


def test_removes_page_number_only_lines():
    doc = _doc(
        [
            _el("12", "text", page=12),
            _el("1 / 10", "text"),
            _el("Page 3", "text"),
            _el("第 5 頁", "text"),
            _el("Section 2 Overview", "text"),
        ]
    )
    cleaned = clean_document(doc)
    assert [e.text for e in cleaned.elements] == ["Section 2 Overview"]


def test_removes_symbol_only_paragraphs():
    doc = _doc([_el("-----", "text"), _el("•••", "text"), _el("Has content", "text")])
    cleaned = clean_document(doc)
    assert [e.text for e in cleaned.elements] == ["Has content"]


def test_preserves_short_headings():
    doc = _doc([_el("KPI", "section_header", page=1)])
    cleaned = clean_document(doc)
    assert [e.text for e in cleaned.elements] == ["KPI"]


def test_preserves_tables_and_pictures():
    table_md = "| A | B |\n|---|---|\n| 1 | 2 |"
    doc = _doc([_el(table_md, "table", page=1), _el("[figure]", "picture", slide=2)])
    cleaned = clean_document(doc)
    types = [e.element_type for e in cleaned.elements]
    assert types == ["table", "picture"]
    assert cleaned.elements[0].text == table_md


def test_preserves_provenance_on_kept_elements():
    doc = _doc([_el("Slide title", "section_header", slide=5)])
    cleaned = clean_document(doc)
    kept = cleaned.elements[0]
    assert kept.slide_number == 5
    assert kept.page_number is None


def test_normalizes_internal_whitespace():
    doc = _doc([_el("too    many\n\nspaces", "text")])
    cleaned = clean_document(doc)
    assert cleaned.elements[0].text == "too many spaces"


def test_num_elements_matches_after_cleaning():
    doc = _doc([_el("Intro", "text"), _el("   ", "text"), _el("Heading", "section_header")])
    cleaned = clean_document(doc)
    assert cleaned.num_elements == len(cleaned.elements) == 2
