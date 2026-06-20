"""首頁（landing page）。

在根路徑 ``/`` 提供一個自包含的 HTML 介紹頁，讓使用者了解本專案在做什麼、
有哪些入口（API 文件、健康檢查、MCP 端點），以及目前 MCP server 對外提供
哪些 tools 與 resources。

工具／資源清單是**動態**從執行中的 :data:`app.mcp_server.mcp` 實例讀出的，
因此程式碼新增工具後首頁會自動反映，不需要另外維護一份清單。

頁面刻意做成單檔、inline CSS、零外部相依（不依賴任何 CDN），確保部署到
Zeabur 後首屏即可顯示。
"""

from __future__ import annotations

import html

# 對應到 FastAPI / 掛載點的固定入口連結（皆為相對路徑，與部署網域無關）。
_LINKS = [
    ("API 文件 (Swagger UI)", "/docs", "互動式 REST API 文件，可直接在瀏覽器試打上傳等端點。"),
    ("API 文件 (ReDoc)", "/redoc", "另一種唯讀、易讀的 API 參考排版。"),
    ("健康檢查", "/health", "存活探測；回傳 service 名稱與版本。"),
    ("文件目錄 (REST)", "/documents", "列出所有已匯入的文件（GET）。"),
]

# 對應 CLAUDE.md 的範例查詢。
_EXAMPLE_QUERIES = [
    "What is the yield improvement plan?",
    "Show me the KPI table from Q4 report.",
    "Summarize slide 5.",
]

_TECH_STACK = [
    ("Language", "Python 3.11"),
    ("API", "FastAPI"),
    ("Parsing", "Docling (+ OCR)"),
    ("Dense Retrieval", "BGE Embedding"),
    ("Sparse Retrieval", "BM25"),
    ("Fusion", "Reciprocal Rank Fusion"),
    ("Vector DB", "Chroma (embedded)"),
    ("MCP Framework", "FastMCP"),
]


def _esc(value: object) -> str:
    """HTML 轉義（避免工具描述中的特殊字元破壞版面）。"""
    return html.escape(str(value), quote=True)


def _render_tool_params(parameters: dict) -> str:
    """把工具的 JSON schema 參數渲染成一串 ``name: type`` 標籤。"""
    props = (parameters or {}).get("properties", {})
    if not props:
        return '<span class="muted">無參數</span>'
    required = set((parameters or {}).get("required", []))
    pills: list[str] = []
    for name, spec in props.items():
        ptype = _esc(spec.get("type", "any"))
        req = "" if name in required else '<span class="opt">?</span>'
        pills.append(
            f'<span class="param"><code>{_esc(name)}{req}</code>'
            f'<span class="ptype">{ptype}</span></span>'
        )
    return "".join(pills)


def _render_tools(tools: list) -> str:
    cards: list[str] = []
    for tool in tools:
        cards.append(
            f"""
            <div class="card tool">
              <div class="tool-head">
                <code class="tool-name">{_esc(tool.name)}</code>
              </div>
              <p class="tool-desc">{_esc(tool.description or "")}</p>
              <div class="params">{_render_tool_params(getattr(tool, "parameters", {}) or {})}</div>
            </div>"""
        )
    return "\n".join(cards)


def _render_resources(resources: list, templates: list) -> str:
    rows: list[str] = []
    for res in resources:
        rows.append(
            f'<li><code>{_esc(res.uri)}</code>'
            f'<span class="rdesc">{_esc(res.description or res.name)}</span></li>'
        )
    for tpl in templates:
        rows.append(
            f'<li><code>{_esc(tpl.uri_template)}</code>'
            f'<span class="rdesc">{_esc(tpl.description or tpl.name)}</span></li>'
        )
    if not rows:
        return '<li class="muted">尚未註冊任何 resource。</li>'
    return "\n".join(rows)


def render_landing_page(
    *,
    app_name: str,
    version: str,
    tools: list,
    resources: list,
    templates: list,
) -> str:
    """組出完整的首頁 HTML。

    Args:
        app_name: 應用程式名稱（顯示於標題）。
        version: 應用程式版本。
        tools: ``mcp.list_tools()`` 的結果（每項有 name/description/parameters）。
        resources: ``mcp.list_resources()`` 的結果（每項有 uri/name/description）。
        templates: ``mcp.list_resource_templates()`` 的結果（有 uri_template）。
    """
    links_html = "\n".join(
        f"""
        <a class="card link" href="{href}">
          <div class="link-title">{_esc(title)} <span class="arrow">→</span></div>
          <div class="link-path"><code>{_esc(href)}</code></div>
          <p class="link-desc">{_esc(desc)}</p>
        </a>"""
        for title, href, desc in _LINKS
    )

    queries_html = "\n".join(
        f'<li><code>{_esc(q)}</code></li>' for q in _EXAMPLE_QUERIES
    )

    stack_html = "\n".join(
        f"<tr><th>{_esc(area)}</th><td>{_esc(choice)}</td></tr>"
        for area, choice in _TECH_STACK
    )

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(app_name)}</title>
<style>
  :root {{
    --bg: #0d1117; --panel: #161b22; --border: #30363d;
    --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff; --accent2: #3fb950;
    --code-bg: #1f2630;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang TC",
      "Microsoft JhengHei", Roboto, Helvetica, Arial, sans-serif;
    line-height: 1.65; -webkit-font-smoothing: antialiased;
  }}
  a {{ color: var(--accent); text-decoration: none; }}
  code {{
    font-family: "SF Mono", "Cascadia Code", Consolas, "Liberation Mono", monospace;
    background: var(--code-bg); padding: .12em .4em; border-radius: 5px;
    font-size: .9em; color: #d2d9e0;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 0 20px 80px; }}
  header {{
    border-bottom: 1px solid var(--border);
    background: linear-gradient(180deg, #11151c 0%, var(--bg) 100%);
    padding: 56px 20px 40px;
  }}
  header .inner {{ max-width: 960px; margin: 0 auto; }}
  .badge {{
    display: inline-block; font-size: .75rem; color: var(--accent2);
    border: 1px solid var(--accent2); border-radius: 999px;
    padding: 2px 10px; margin-bottom: 14px; letter-spacing: .04em;
  }}
  h1 {{ font-size: 2.1rem; margin: 0 0 8px; line-height: 1.2; }}
  .tagline {{ color: var(--muted); font-size: 1.08rem; max-width: 680px; margin: 0; }}
  .ver {{ color: var(--muted); font-size: .85rem; margin-top: 10px; }}
  section {{ margin-top: 44px; }}
  h2 {{
    font-size: 1.25rem; margin: 0 0 16px; padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
  }}
  .grid {{ display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); }}
  .card {{
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 10px; padding: 16px 18px;
  }}
  a.link {{ display: block; transition: border-color .15s, transform .15s; }}
  a.link:hover {{ border-color: var(--accent); transform: translateY(-2px); }}
  .link-title {{ font-weight: 600; color: var(--text); }}
  .arrow {{ color: var(--accent); }}
  .link-path {{ margin: 4px 0 8px; }}
  .link-desc {{ margin: 0; color: var(--muted); font-size: .88rem; }}
  .tool-name {{ font-size: 1rem; color: var(--accent2); background: transparent; padding: 0; font-weight: 600; }}
  .tool-desc {{ margin: 6px 0 12px; color: var(--text); font-size: .92rem; }}
  .params {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .param {{ display: inline-flex; align-items: center; gap: 6px;
    background: var(--code-bg); border: 1px solid var(--border);
    border-radius: 6px; padding: 2px 8px; font-size: .82rem; }}
  .param code {{ background: transparent; padding: 0; }}
  .param .ptype {{ color: var(--muted); font-size: .78rem; }}
  .opt {{ color: var(--muted); }}
  .endpoint {{
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px;
  }}
  .endpoint .row {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .endpoint code#mcp-url {{ font-size: .95rem; color: var(--accent); }}
  button.copy {{
    background: var(--accent); color: #fff; border: 0; border-radius: 6px;
    padding: 5px 12px; cursor: pointer; font-size: .82rem;
  }}
  button.copy:hover {{ opacity: .9; }}
  ul.plain {{ list-style: none; padding: 0; margin: 0; }}
  ul.plain li {{ padding: 8px 0; border-bottom: 1px solid var(--border); }}
  ul.plain li:last-child {{ border-bottom: 0; }}
  .rdesc {{ color: var(--muted); font-size: .88rem; margin-left: 10px; }}
  ul.queries {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }}
  ul.queries code {{ display: block; padding: 10px 14px; }}
  table.stack {{ width: 100%; border-collapse: collapse; }}
  table.stack th, table.stack td {{
    text-align: left; padding: 9px 14px; border-bottom: 1px solid var(--border); font-weight: 400;
  }}
  table.stack th {{ color: var(--muted); width: 200px; }}
  pre.flow {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
    padding: 18px; overflow-x: auto; color: var(--muted); font-size: .85rem; line-height: 1.5;
  }}
  .muted {{ color: var(--muted); }}
  footer {{ margin-top: 56px; padding-top: 20px; border-top: 1px solid var(--border);
    color: var(--muted); font-size: .85rem; }}
</style>
</head>
<body>
<header>
  <div class="inner">
    <span class="badge">REMOTE MCP SERVER</span>
    <h1>{_esc(app_name)}</h1>
    <p class="tagline">
      企業文件知識庫系統：匯入 DOCX / PDF / PPTX，以 Docling 解析、清洗、
      具語意邊界切塊，建立 BGE + BM25 混合檢索索引，並透過 Model Context
      Protocol 對 Claude Desktop 等 AI Agent 提供查詢能力。
    </p>
    <div class="ver">v{_esc(version)} · FastAPI + FastMCP</div>
  </div>
</header>

<div class="wrap">

  <section>
    <h2>快速入口</h2>
    <div class="grid">
      {links_html}
    </div>
  </section>

  <section>
    <h2>連線 MCP Server</h2>
    <div class="endpoint">
      <p class="muted" style="margin-top:0">
        將你的 MCP 客戶端（Claude Desktop / Claude Code）指向以下端點即可使用。
        此為 streamable HTTP 端點，無法直接用瀏覽器開啟。
      </p>
      <div class="row">
        <code id="mcp-url">/mcp</code>
        <button class="copy" onclick="copyMcp()">複製</button>
        <span id="copied" class="muted" style="display:none">已複製 ✓</span>
      </div>
    </div>
  </section>

  <section>
    <h2>MCP Tools <span class="muted" style="font-size:.8rem">（{len(tools)} 個）</span></h2>
    <div class="grid">
      {_render_tools(tools)}
    </div>
  </section>

  <section>
    <h2>MCP Resources</h2>
    <div class="card">
      <ul class="plain">
        {_render_resources(resources, templates)}
      </ul>
    </div>
  </section>

  <section>
    <h2>範例查詢</h2>
    <ul class="queries">
      {queries_html}
    </ul>
  </section>

  <section>
    <h2>處理流程</h2>
    <pre class="flow">DOCX / PDF / PPTX
    -&gt; Docling Parser (含圖片 OCR)
    -&gt; Cleaning Pipeline (去重複頁首頁尾 / 頁碼 / 空白)
    -&gt; Metadata-aware Chunking (沿標題 / 頁 / 表格邊界切)
    -&gt; Hybrid Search Index (BGE dense + BM25 sparse, RRF 融合, Chroma)
    -&gt; Remote MCP Server (FastMCP)
    -&gt; Claude Desktop / AI Agent</pre>
  </section>

  <section>
    <h2>技術選型</h2>
    <table class="stack">
      {stack_html}
    </table>
  </section>

  <footer>
    {_esc(app_name)} · 以 AI-only workflow（Claude Code + MCP）開發。
  </footer>

</div>

<script>
  // 用當前網域組出完整的 MCP 端點 URL（在 localhost 與正式網域都正確）。
  (function () {{
    var origin = window.location.origin;
    document.getElementById('mcp-url').textContent = origin + '/mcp';
  }})();
  function copyMcp() {{
    var url = document.getElementById('mcp-url').textContent;
    navigator.clipboard.writeText(url).then(function () {{
      var c = document.getElementById('copied');
      c.style.display = 'inline';
      setTimeout(function () {{ c.style.display = 'none'; }}, 1800);
    }});
  }}
</script>
</body>
</html>"""
