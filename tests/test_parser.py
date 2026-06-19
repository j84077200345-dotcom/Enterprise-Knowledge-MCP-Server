"""Step 3 測試：Docling 解析器。

以程式動態產生 DOCX，使測試可離線、具決定性且快速（DOCX 後端不像 PDF，
不需要下載 ML 模型）。
"""

from __future__ import annotations

import pytest

from app.models import ParsedDocument
from app.services.parser import get_parser

docx = pytest.importorskip("docx")  # python-docx，隨 docling 一併安裝


@pytest.fixture(scope="module")
def sample_docx(tmp_path_factory):
    path = tmp_path_factory.mktemp("parser") / "report.docx"
    document = docx.Document()
    document.add_heading("Quarterly Report", level=1)
    document.add_paragraph("Introduction paragraph about the yield improvement plan.")
    document.add_heading("KPI Section", level=2)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Yield"
    table.cell(1, 1).text = "98%"
    document.save(path)
    return path


@pytest.fixture(scope="module")
def parsed(sample_docx) -> ParsedDocument:
    return get_parser().parse(
        path=sample_docx,
        document_id="doc-test",
        filename="report.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


def test_parse_returns_document_with_elements(parsed):
    assert isinstance(parsed, ParsedDocument)
    assert parsed.document_id == "doc-test"
    assert parsed.num_elements == len(parsed.elements)
    assert parsed.num_elements > 0


def test_parse_captures_headings_and_text(parsed):
    types = {el.element_type for el in parsed.elements}
    assert "section_header" in types
    assert "text" in types
    texts = " ".join(el.text for el in parsed.elements)
    assert "yield improvement plan" in texts.lower()


def test_parse_extracts_table_as_markdown(parsed):
    tables = [el for el in parsed.elements if el.element_type == "table"]
    assert len(tables) == 1
    md = tables[0].text
    # 應包含 Markdown 表格的分隔線（|）以及各儲存格的值。
    assert "|" in md
    assert "Metric" in md and "Yield" in md and "98%" in md


def test_parse_has_no_empty_text_elements(parsed):
    assert all(el.text.strip() for el in parsed.elements)
