"""Bootstrap 冒煙測試（smoke test）：FastAPI 健康檢查端點與 MCP 接線。"""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.main import app
from app.mcp_server import mcp


def test_health_endpoint_returns_ok() -> None:
    # with 區塊（context manager）會觸發 (MCP) lifespan 的啟動／關閉。
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_mcp_health_tool_registered() -> None:
    tools = asyncio.run(mcp.list_tools())
    assert "health" in {tool.name for tool in tools}
