"""Step 3 的 PPTX 處理測試：多列表格與圖片擷取。

針對在真實簡報上發現的兩個問題做回歸（regression）防護：
  * 表格先前「看起來」會掉內文（其實只是顯示層的截斷；此處驗證內文列確實有被
    解析出來），以及
  * 圖片若沒有 caption 會被丟棄（現在會保留，並附上 OCR 文字）。
"""

from __future__ import annotations

import pytest

from app.services.parser import DoclingParser

pptx = pytest.importorskip("pptx")  # python-pptx（docling 的相依套件）
PILImage = pytest.importorskip("PIL.Image")
PILDraw = pytest.importorskip("PIL.ImageDraw")


@pytest.fixture(scope="module")
def sample_pptx(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("pptx")

    image_path = workdir / "chart.png"
    img = PILImage.new("RGB", (480, 160), "white")
    PILDraw.Draw(img).text((10, 70), "REVENUE GROWTH", fill="black")
    img.save(image_path)

    from pptx.util import Inches

    prs = pptx.Presentation()
    slide1 = prs.slides.add_slide(prs.slide_layouts[5])
    slide1.shapes.title.text = "Quarterly KPIs"
    table = slide1.shapes.add_table(
        3, 2, Inches(1), Inches(2), Inches(6), Inches(2)
    ).table
    table.cell(0, 0).text, table.cell(0, 1).text = "Metric", "Value"
    table.cell(1, 0).text, table.cell(1, 1).text = "Yield", "98%"
    table.cell(2, 0).text, table.cell(2, 1).text = "Cost", "$1.2M"

    slide2 = prs.slides.add_slide(prs.slide_layouts[6])
    slide2.shapes.add_picture(str(image_path), Inches(1), Inches(1), Inches(5), Inches(2))

    out = workdir / "deck.pptx"
    prs.save(out)
    return out


@pytest.fixture(scope="module")
def parsed(sample_pptx):
    # 啟用 OCR，以便還原圖片中的文字。
    parser = DoclingParser(ocr_images=True)
    return parser.parse(
        path=sample_pptx,
        document_id="pptx-test",
        filename="deck.pptx",
        content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )


def test_table_body_is_parsed_not_just_header(parsed):
    tables = [el for el in parsed.elements if el.element_type == "table"]
    assert len(tables) == 1
    md = tables[0].text
    # 必須包含內文列，而不只是表頭。
    assert "Yield" in md and "98%" in md
    assert "Cost" in md and "$1.2M" in md


def test_pictures_are_not_dropped(parsed):
    pictures = [el for el in parsed.elements if el.element_type == "picture"]
    assert len(pictures) >= 1
    # 每張被保留的圖片都有非空文字（OCR 文字或佔位符）。
    assert all(el.text.strip() for el in pictures)


def test_pptx_elements_carry_slide_numbers(parsed):
    assert any(el.slide_number is not None for el in parsed.elements)
    assert all(el.page_number is None for el in parsed.elements)
