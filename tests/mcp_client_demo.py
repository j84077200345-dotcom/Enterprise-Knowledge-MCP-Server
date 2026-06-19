"""Remote MCP client demo (Step 10 verification).

Connects to the running Remote MCP server over its streamable-HTTP endpoint and
drives the documented path end-to-end:

    Client  ->  MCP Server  ->  search_documents  ->  Result

Run the server first (in another terminal):

    kb_mcp_env\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Then run this demo:

    kb_mcp_env\\Scripts\\python.exe tests\\mcp_client_demo.py
    kb_mcp_env\\Scripts\\python.exe tests\\mcp_client_demo.py --url http://127.0.0.1:8000/mcp/ "yield improvement plan"

It lists the server's tools/resources, runs the README example queries (or a
query you pass on the command line) and prints the retrieved chunks. Watch the
server's console for the matching "MCP tool invoked / retrieved N chunk(s)" log
lines.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from fastmcp import Client

DEFAULT_URL = "http://127.0.0.1:8000/mcp/"

# README "Example Queries" — exercise English, table lookup and slide content.
EXAMPLE_QUERIES = [
    "What is the yield improvement plan?",
    "Show me the KPI table from Q4 report.",
    "Summarize slide 5.",
]


def _print_results(query: str, payload: dict) -> None:
    results = payload.get("results", [])
    print(f"\n=== Query: {query}")
    print(f"    {len(results)} chunk(s) returned")
    for i, r in enumerate(results, 1):
        loc = f"page {r['page_number']}" if r.get("page_number") else (
            f"slide {r['slide_number']}" if r.get("slide_number") else "-"
        )
        snippet = " ".join(r.get("content", "").split())
        if len(snippet) > 120:
            snippet = snippet[:117] + "..."
        print(f"    {i}. [{r.get('score', 0):.4f}] {r['filename']} ({loc}) {r['chunk_id']}")
        print(f"       {snippet}")


async def run(url: str, queries: list[str]) -> int:
    client = Client(url)
    try:
        async with client:
            await client.ping()

            tools = await client.list_tools()
            print("Connected to MCP server:", url)
            print("Tools:", ", ".join(sorted(t.name for t in tools)))

            resources = await client.list_resources()
            templates = await client.list_resource_templates()
            # Client-side protocol objects expose the camelCase ``uriTemplate``.
            res_uris = [str(r.uri) for r in resources] + [
                getattr(t, "uriTemplate", getattr(t, "uri_template", str(t))) for t in templates
            ]
            print("Resources:", ", ".join(res_uris) or "(none)")

            # documents://all — show what the knowledge base currently holds.
            try:
                catalogue = await client.read_resource("documents://all")
                import json

                docs = json.loads(catalogue[0].text).get("documents", [])
                print(f"\nIndexed documents ({len(docs)}):")
                for d in docs:
                    print(f"  - {d['document_id']}: {d['filename']} "
                          f"({d['num_chunks']} chunks)")
            except Exception as exc:  # resource is optional for the demo
                print("Could not read documents://all:", exc)

            for q in queries:
                result = await client.call_tool("search_documents", {"query": q, "top_k": 3})
                _print_results(q, result.data)
        return 0
    except Exception as exc:
        print(f"\n[ERROR] Could not complete MCP session against {url}: {exc}")
        print("Is the server running?  Start it with:")
        print("  kb_mcp_env\\Scripts\\python.exe -m uvicorn app.main:app "
              "--host 127.0.0.1 --port 8000")
        return 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Remote MCP client demo")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"MCP endpoint (default: {DEFAULT_URL})")
    parser.add_argument("queries", nargs="*", help="Override queries (default: README examples)")
    args = parser.parse_args(argv[1:])

    queries = args.queries or EXAMPLE_QUERIES
    return asyncio.run(run(args.url, queries))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
