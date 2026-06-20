"""首頁（landing page）測試：根路徑回傳 HTML，並動態列出 MCP tools／resources。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_landing_page_served_as_html() -> None:
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Enterprise Knowledge MCP Server" in response.text


def test_landing_page_lists_mcp_tools_and_resources() -> None:
    with TestClient(app) as client:
        body = client.get("/").text

    # 工具清單是動態從 mcp 實例讀出的，應涵蓋全部已註冊工具。
    for tool_name in ("search_documents", "list_documents", "get_document", "get_chunk"):
        assert tool_name in body
    # resources（含 URI 模板）也應出現。
    assert "documents://all" in body
    assert "documents://{document_id}" in body
    # 主要入口連結。
    assert "/docs" in body
    assert "/mcp" in body
