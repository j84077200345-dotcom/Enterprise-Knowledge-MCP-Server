"""開發輔助工具：對單一檔案跑完整 pipeline，並把結果索引進 Chroma。

    kb_mcp_env\\Scripts\\python.exe scripts\\ingest_file.py "C:\\path\\to\\deck.pptx" "query one" "query two"

流程：Docling 解析 -> 清洗 -> metadata-aware 切塊 -> embedding（BGE）-> Chroma。
接著會用傳入的範例查詢實際跑一次檢索，方便你肉眼檢視結果。會寫入 settings 中
真正的 persist 目錄（CHROMA_PERSIST_DIR）。
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import ALLOWED_EXTENSIONS  # noqa: E402
from app.services.pipeline import index_document  # noqa: E402
from app.services.retriever import get_retriever  # noqa: E402
from app.services.vector_store import get_vector_store  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2

    path = Path(argv[1])
    if not path.exists():
        print(f"File not found: {path}")
        return 1

    # 第 2 個之後的參數都當作要試跑的查詢字串。
    queries = list(argv[2:])
    content_type = ALLOWED_EXTENSIONS.get(path.suffix.lower(), "application/octet-stream")

    # 跑完整 pipeline（解析 -> 清洗 -> 切塊 -> embedding -> 索引），
    # 與 HTTP 上傳端點共用同一份邏輯（app/services/pipeline.py）。
    print(f"Parsing & indexing {path.name} ...")
    indexed = index_document(
        path=path,
        document_id=path.stem,
        filename=path.name,
        content_type=content_type,
    )
    store = get_vector_store()
    print(f"Indexed {indexed} chunks. Collection now holds {store.count()}.")

    retriever = get_retriever()

    # 用範例查詢試跑混合檢索（dense + BM25）。
    for q in queries or ["What is this document about?"]:
        print(f"\nQuery: {q!r}  (hybrid: dense + BM25)\n" + "-" * 60)
        for r in retriever.search(q, top_k=3):
            loc = f"slide={r.slide_number}" if r.slide_number else f"page={r.page_number}"
            print(f"  [{r.score:.3f}] {r.chunk_id} ({r.chunk_type}, {loc}) {r.section_title!r}")
            print(f"        {r.content.replace(chr(10), ' ')[:90]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
