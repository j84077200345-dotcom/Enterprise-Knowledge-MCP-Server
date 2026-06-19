# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 專案名稱

Unstructured Data Pipeline & Remote MCP Server

---

# 專案目標

建立一套 Production Ready 的企業文件知識庫系統。

系統需能：

1. 讀取非結構化文件
2. 擷取與清洗內容
3. 建立可搜尋知識庫
4. 封裝成 Remote MCP Server
5. 供 Claude Desktop 或其他 Agent 查詢

---

# 必須完成的功能

## 文件輸入

支援：

* DOCX
* PDF
* PPTX

文件內容可能包含：

* 多頁內容
* Header
* Footer
* Table
* Image
* Caption
* Slide Structure

---

## 文件處理

需完成：

### Parsing

使用：

```text
Docling
```

作為主要 Parser。

避免使用簡單的 PDF OCR 取代。

---

### Cleaning

移除：

* 重複 Header
* 重複 Footer
* 空白內容
* 無意義段落

保留：

* 文件結構
* 頁碼
* 投影片頁碼

---

### Chunking

Chunk 必須保留 Metadata。

禁止直接固定字數切割。

優先策略：

```text
Document A
 ├── Page
 │    ├── Section
 │    ├── Table
 │    └── Figure
```

Chunk 應保留語意邊界。

---

# 最終架構

```text
DOCX / PDF / PPTX
    ↓
Docling Parser
    ↓
Cleaning Pipeline
    ↓
Metadata Aware Chunking
    ↓
Hybrid Search Index
    ↓
Remote MCP Server
    ↓
Claude Desktop
```

---

# 技術選型

經評估後固定採用：

| 項目               | 技術               |
| ---------------- | ---------------- |
| Language         | Python 3.11      |
| API              | FastAPI          |
| Parsing          | Docling          |
| Search           | Hybrid Retrieval |
| Dense Retrieval  | BGE Embedding    |
| Sparse Retrieval | BM25             |
| Vector DB        | Chroma (embedded) |
| MCP Framework    | FastMCP          |
| Deployment       | Docker           |
| Testing          | Pytest           |

---

# MCP Server 設計

核心重點之一 : 需實作 Remote MCP Server。

使用：

```python
FastMCP
```

---

# MCP Tools

至少提供：

## search_documents

輸入：

```json
{
  "query": "yield improvement"
}
```

輸出：

```json
{
  "results": [...]
}
```

用途：

搜尋最相關 Chunk。

---

## get_document

輸入：

```json
{
  "document_id": "xxx"
}
```

輸出：

文件 Metadata。

---

## get_chunk

輸入：

```json
{
  "chunk_id": "xxx"
}
```

輸出：

Chunk 詳細內容。

---

## list_documents

列出所有已匯入文件。

---

# MCP Resources

至少提供：

## documents://all

所有文件

---

## documents://{document_id}

指定文件

---

# Metadata 設計

每個 Chunk 必須保存：

```json
{
  "document_id": "",
  "filename": "",
  "page_number": 1,
  "slide_number": null,
  "chunk_id": "",
  "chunk_type": "",
  "content": ""
}
```

---

# 搜尋策略

採用：

```text
Hybrid Search
```

組成：

```text
Dense Embedding
+
BM25
```

避免僅使用：

```text
SQLite FTS
```

作為最終方案。

SQLite FTS 可作為開發階段驗證。

---

# Deployment Requirement

符合題目要求：

需部署至公開網址。

推薦：

* Zeabur
* Railway
* Render

至少需提供：

```text
https://xxx.com
```

可存取 MCP Server。

---

# 驗證需求

必須提供：

## MCP Client Script

例如：

```bash
python tests/mcp_client_demo.py
```

驗證：

```text
Client
   ↓
MCP Server
   ↓
Search Tool
   ↓
Return Result
```

---

## Server Log

需能看到：

```text
Tool Invoked
Search Query
Retrieved Chunks
```

---

## Example Queries

README 必須提供：

```text
What is the yield improvement plan?

Show me the KPI table from Q4 report.

Summarize slide 5.
```

---

# AI Workflow Requirement

題目明確要求：

AI-only workflow

因此：

README 必須說明：

## 使用工具

例如：

* Claude Code
* Claude Skills
* GPT-5
* MCP

---

## Agent Workflow

需記錄：

1. 規劃
2. 開發
3. Code Review
4. 測試

---

# Git Requirement

必須保留完整 Commit History。

禁止：

```bash
git commit -m "final version"
```

應保持：

```bash
feat: add upload pipeline
feat: add docling parser
feat: add chunking pipeline
feat: add chroma indexing
feat: add mcp search tools
test: add mcp integration test
```

---

# 開發順序

必須依序完成。

## Step 1

Project Bootstrap

建立：

* FastAPI
* FastMCP
* Docker
* Pytest

Commit：

```bash
git commit -m "chore: initialize project"
```

---

## Step 2

Document Upload

Commit：

```bash
git commit -m "feat: add document upload"
```

---

## Step 3

Docling Parser

Commit：

```bash
git commit -m "feat: add docling parser"
```

---

## Step 4

Cleaning Pipeline

Commit：

```bash
git commit -m "feat: add content cleaning pipeline"
```

---

## Step 5

Chunking

Commit：

```bash
git commit -m "feat: add metadata aware chunking"
```

---

## Step 6

Chroma Indexing

Commit：

```bash
git commit -m "feat: add chroma indexing"
```

---

## Step 7

Hybrid Search

Commit：

```bash
git commit -m "feat: add hybrid retrieval"
```

---

## Step 8

MCP Tools

Commit：

```bash
git commit -m "feat: add mcp tools"
```

---

## Step 9

MCP Resources

Commit：

```bash
git commit -m "feat: add mcp resources"
```

---

## Step 10

Integration Test

Commit：

```bash
git commit -m "test: add mcp integration test"
```

---

# Claude 開發規則

每次開發前必須先輸出：

1. 本步驟目標
2. 為何需要此步驟
3. 修改哪些檔案
4. 測試方式
5. Commit Message

說明完成後才開始產生程式碼。

禁止一次產生整個系統。

每次只完成一個 Step。
dependencies installed yet)
- `.claude/` — Claude Code settings

There is no source code, dependency manifest (`requirements.txt` / `pyproject.toml`), README, or git repository yet. The directory name indicates the intended goal: an **Enterprise Knowledge MCP Server** (a [Model Context Protocol](https://modelcontextprotocol.io) server exposing enterprise knowledge to LLM clients).

> When real code lands, update this file with the actual build/test/run commands and architecture. Do not document an architecture that does not yet exist.

## Environment

- Platform: Windows. The virtual environment uses Windows-style paths (`kb_mcp_env\Scripts\`).
- Activate the venv: `kb_mcp_env\Scripts\Activate.ps1` (PowerShell)
- Run Python directly without activating: `kb_mcp_env\Scripts\python.exe ...`
- List installed packages: `kb_mcp_env\Scripts\python.exe -m pip freeze`
