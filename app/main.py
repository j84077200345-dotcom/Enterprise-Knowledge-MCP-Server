"""FastAPI 應用程式進入點。

對外提供 REST 介面（健康檢查、文件上傳與管理），
並將 Remote MCP server 掛載於 ``/mcp`` 之下。
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app import __version__
from app.api.documents import router as documents_router
from app.config import get_settings
from app.landing import render_landing_page
from app.mcp_server import mcp

settings = get_settings()
logging.basicConfig(level=settings.log_level)

# MCP server 的 ASGI app（streamable HTTP transport）。其 lifespan 必須傳遞給
# FastAPI，MCP 的 session manager 才能正確啟動／關閉。
mcp_app = mcp.http_app(path="/")


def create_app() -> FastAPI:
    """應用程式工廠（application factory）。"""
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=mcp_app.lifespan,
    )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def landing() -> HTMLResponse:
        """首頁：專案介紹 + 入口連結 + 動態列出 MCP tools／resources。"""
        return HTMLResponse(
            render_landing_page(
                app_name=settings.app_name,
                version=__version__,
                tools=await mcp.list_tools(),
                resources=await mcp.list_resources(),
                templates=await mcp.list_resource_templates(),
            )
        )

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        """存活探測（liveness probe）。"""
        return {"status": "ok", "service": settings.app_name, "version": __version__}

    # REST 路由
    app.include_router(documents_router)

    # Remote MCP server 掛載於 /mcp
    app.mount("/mcp", mcp_app)

    return app


app = create_app()
