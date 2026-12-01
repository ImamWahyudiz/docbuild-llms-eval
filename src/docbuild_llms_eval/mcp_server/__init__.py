"""Layer 2 read-only FastMCP server for docbuild llms.txt and Markdown outputs."""

from docbuild_llms_eval.mcp_server.server import DocsStore, create_server, resolve_safe_path

__all__ = [
    "DocsStore",
    "create_server",
    "resolve_safe_path",
]
