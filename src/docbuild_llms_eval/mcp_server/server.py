"""FastMCP server entrypoint for docbuild-llms-mcp."""

from __future__ import annotations

import sys
from typing import Any


def create_server() -> Any:
    """Create and configure the docbuild-llms-mcp FastMCP instance."""
    try:
        from fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "fastmcp is required to run docbuild-llms-mcp. "
            "Install it with: uv sync --extra mcp"
        ) from exc

    return FastMCP("docbuild-llms-mcp")


def main() -> None:
    """Run the docbuild-llms-mcp server."""
    try:
        server = create_server()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    server.run()
