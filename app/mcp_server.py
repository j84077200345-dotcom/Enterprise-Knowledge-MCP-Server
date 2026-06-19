"""Remote MCP server（FastMCP）。

先建立 FastMCP server 骨架，並提供一個 ``health`` 工具作為存活檢查。
搜尋／文件相關的工具與 resources 於後續步驟加入。
"""

from __future__ import annotations

from fastmcp import FastMCP

from app.config import get_settings

settings = get_settings()

mcp: FastMCP = FastMCP(
    name=settings.app_name,
    instructions=(
        "Enterprise document knowledge base. Tools for searching and retrieving "
        "document chunks and metadata are added in later steps."
    ),
)


def health() -> dict[str, str]:
    """回傳 server 的存活資訊。"""
    return {"status": "ok", "service": settings.app_name}


# 將純函式註冊為 MCP 工具（具副作用；函式名稱仍可直接呼叫，方便測試）。
mcp.tool(health)
