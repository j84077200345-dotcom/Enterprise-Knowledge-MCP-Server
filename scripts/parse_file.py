"""開發輔助工具：用 Docling 解析器解析單一檔案並印出結果。

用法（在專案根目錄下，使用 venv 的 python）：

    kb_mcp_env\\Scripts\\python.exe scripts\\parse_file.py "C:\\path\\to\\deck.pptx"
    kb_mcp_env\\Scripts\\python.exe scripts\\parse_file.py "deck.pptx" --preview
    kb_mcp_env\\Scripts\\python.exe scripts\\parse_file.py "deck.pptx" --clean --preview

預設會印出每個元素的完整文字（讓多列表格與 OCR 圖片文字都看得到）。
加上 --preview 只印每個元素的第一行；加上 --clean 則在印出前先跑 Step 4 清洗
pipeline。此工具在 pipeline 接上 HTTP 端點前，方便手動驗證解析（PPTX 投影片編號、
表格內容、圖片 OCR）與清洗結果。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 確保 UTF-8 輸出，避免 CJK 文字讓 Windows console（cp950）當掉。
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# 以腳本方式執行時，讓專案根目錄可被 import。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import ALLOWED_EXTENSIONS  # noqa: E402
from app.services.chunker import chunk_document  # noqa: E402
from app.services.cleaner import clean_document  # noqa: E402
from app.services.parser import get_parser  # noqa: E402


def main(argv: list[str]) -> int:
    # 解析旗標與位置參數（檔案路徑）。
    args = [a for a in argv[1:] if not a.startswith("--")]
    preview = "--preview" in argv[1:]
    do_clean = "--clean" in argv[1:]
    do_chunk = "--chunk" in argv[1:]
    if len(args) != 1:
        print(__doc__)
        return 2

    path = Path(args[0])
    if not path.exists():
        print(f"File not found: {path}")
        return 1

    ext = path.suffix.lower()
    content_type = ALLOWED_EXTENSIONS.get(ext, "application/octet-stream")

    print(f"Parsing {path.name} ...")
    parsed = get_parser().parse(
        path=path,
        document_id="manual-test",
        filename=path.name,
        content_type=content_type,
    )

    # 選用：清洗（顯示清洗前後的元素數量變化）。
    if do_clean:
        before = parsed.num_elements
        parsed = clean_document(parsed)
        print(f"Cleaning: {before} -> {parsed.num_elements} elements")

    # 選用：切塊並依 chunk 型別統計後印出。
    if do_chunk:
        chunks = chunk_document(parsed)
        by_type: dict[str, int] = {}
        for ch in chunks:
            by_type[ch.chunk_type] = by_type.get(ch.chunk_type, 0) + 1
        print(f"\nChunks: {len(chunks)}  | by type: {by_type}\n" + "=" * 70)
        for ch in chunks:
            loc = (
                f"slide={ch.slide_number}"
                if ch.slide_number is not None
                else f"page={ch.page_number}"
            )
            header = f"{ch.chunk_id} [{ch.chunk_type:<6}] {loc}  section={ch.section_title!r}"
            if preview:
                print(f"{header}  {ch.content.replace(chr(10), ' ')[:100]!r}")
            else:
                print(header)
                for line in ch.content.splitlines() or [""]:
                    print(f"      {line}")
                print("-" * 70)
        return 0

    # 依元素型別印出統計摘要。
    counts: dict[str, int] = {}
    for el in parsed.elements:
        counts[el.element_type] = counts.get(el.element_type, 0) + 1
    print(f"\nElements: {parsed.num_elements}  | by type: {counts}\n" + "=" * 70)

    for i, el in enumerate(parsed.elements, start=1):
        loc = (
            f"slide={el.slide_number}"
            if el.slide_number is not None
            else f"page={el.page_number}"
        )
        header = f"{i:>3}. [{el.element_type:<14}] {loc}"
        if preview:
            first_line = el.text.replace("\n", " ")[:100]
            print(f"{header}  {first_line!r}")
        else:
            print(header)
            for line in el.text.splitlines() or [""]:
                print(f"      {line}")
            print("-" * 70)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
