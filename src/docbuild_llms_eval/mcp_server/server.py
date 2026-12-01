"""Read-only FastMCP server (`docbuild-llms-mcp`) exposing local docbuild outputs."""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from docbuild_llms_eval.evaluator.content_audit import parse_frontmatter
from docbuild_llms_eval.evaluator.index_audit import parse_llms_txt

_HEADING_RE = re.compile(r"^#{1,6}[ \t]+(.+)$", re.MULTILINE)
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)


def resolve_safe_path(root: Path, rel_path: str) -> Path:
    """Resolve `rel_path` inside `root`, rejecting any traversal or symlink escape."""
    resolved_root = root.resolve()
    clean_path = urlsplit(rel_path.strip()).path

    if clean_path.startswith("/"):
        root_prefix = f"/{resolved_root.name}"
        if clean_path == "/docs" or clean_path.startswith("/docs/"):
            if resolved_root.name == "docs":
                sub = clean_path.removeprefix("/docs").lstrip("/")
                candidate = (resolved_root / sub).resolve()
            elif (resolved_root / "docs").is_dir():
                candidate = (resolved_root / clean_path.lstrip("/")).resolve()
            else:
                raise ValueError(f"Absolute path outside configured root: {rel_path!r}")
        elif clean_path == root_prefix or clean_path.startswith(f"{root_prefix}/"):
            sub = clean_path.removeprefix(root_prefix).lstrip("/")
            candidate = (resolved_root / sub).resolve()
        else:
            raise ValueError(f"Absolute path outside allowed route prefix: {rel_path!r}")
    else:
        candidate = (resolved_root / clean_path).resolve()

    if not candidate.is_relative_to(resolved_root):
        raise ValueError(f"Path escapes configured root: {rel_path!r}")
    return candidate


def _extract_title(md_text: str, fallback: str) -> str:
    """Extract document title from YAML frontmatter or first Markdown heading."""
    frontmatter, body, _ = parse_frontmatter(md_text)
    if frontmatter and isinstance(frontmatter.get("title"), str) and frontmatter["title"].strip():
        return frontmatter["title"].strip()
    if match := _HEADING_RE.search(body):
        return match.group(1).strip()
    return fallback


class DocsStore:
    """Read-only, path-safe interface over a local docbuild `llms.txt` + `.md` tree."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def list_deliverables(self) -> list[dict[str, Any]]:
        """List available `llms.txt` deliverables under `self.root`."""
        if not self.root.exists():
            return []

        results: list[dict[str, Any]] = []
        for llms_path in sorted(self.root.rglob("llms.txt")):
            resolved = llms_path.resolve()
            if not resolved.is_relative_to(self.root) or not resolved.is_file():
                continue
            rel_parent = llms_path.parent.relative_to(self.root)
            deliverable = "." if str(rel_parent) == "." else rel_parent.as_posix()
            titles, _, _, entries = parse_llms_txt(resolved.read_text(encoding="utf-8"))
            results.append(
                {
                    "deliverable": deliverable,
                    "llms_txt": llms_path.relative_to(self.root).as_posix(),
                    "titles": titles,
                    "entry_count": len(entries),
                }
            )
        return results

    def get_llms_index(self, deliverable: str = ".") -> str:
        """Return the `llms.txt` content for `deliverable`."""
        target_dir = resolve_safe_path(self.root, deliverable)
        llms_path = target_dir / "llms.txt"
        if not llms_path.is_file() and deliverable.strip() in {".", ""}:
            nested = target_dir / "docs" / "llms.txt"
            if nested.is_file():
                llms_path = nested

        resolved = llms_path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError(f"Index path escapes configured root: {deliverable!r}")
        if not resolved.is_file():
            raise FileNotFoundError(f"llms.txt not found for deliverable: {deliverable!r}")
        return resolved.read_text(encoding="utf-8")

    def read_doc_markdown(self, path: str) -> str:
        """Safely read a `.md` file inside `self.root`."""
        target = resolve_safe_path(self.root, path)
        if target.suffix.lower() != ".md":
            raise ValueError(f"Only .md files can be read, got: {path!r}")
        if not target.is_file():
            raise FileNotFoundError(f"Markdown file not found: {path!r}")
        return target.read_text(encoding="utf-8")

    def search_docs(
        self,
        query: str,
        deliverable: str | None = None,
        max_results: int = 10,
    ) -> list[dict[str, Any]]:
        """Search `.md` files by keyword across titles, headings, and body text."""
        terms = [t for t in query.lower().split() if t]
        if not terms:
            return []

        search_root = resolve_safe_path(self.root, deliverable) if deliverable else self.root
        if not search_root.exists():
            return []

        seen_resolved: set[Path] = set()
        hits: list[dict[str, Any]] = []

        for md_path in sorted(search_root.rglob("*.md")):
            resolved = md_path.resolve()
            if not resolved.is_relative_to(self.root) or not resolved.is_file():
                continue
            if resolved in seen_resolved:
                continue
            seen_resolved.add(resolved)

            text = resolved.read_text(encoding="utf-8")
            rel_path = md_path.relative_to(self.root).as_posix()
            title = _extract_title(text, fallback=md_path.name)
            _, body, _ = parse_frontmatter(text)
            body_no_code = _FENCED_CODE_RE.sub("", body)
            headings_text = " ".join(_HEADING_RE.findall(body_no_code)).lower()
            title_lower = title.lower()
            body_lower = body.lower()

            score = 0
            for term in terms:
                if term in title_lower:
                    score += 5
                if term in headings_text:
                    score += 3
                score += body_lower.count(term)

            if score <= 0:
                continue

            snippet = _extract_snippet(body, terms)
            hits.append(
                {
                    "path": rel_path,
                    "title": title,
                    "score": score,
                    "snippet": snippet,
                }
            )

        hits.sort(key=lambda item: (-item["score"], item["path"]))
        return hits[: max(1, max_results)]


def _extract_snippet(text: str, terms: list[str], radius: int = 80) -> str:
    """Return a single-line excerpt around the first matching term in `text`."""
    lower_text = text.lower()
    for term in terms:
        idx = lower_text.find(term)
        if idx >= 0:
            start = max(0, idx - radius)
            end = min(len(text), idx + len(term) + radius)
            return " ".join(text[start:end].split())
    return " ".join(text[: radius * 2].split())


def create_server(root_dir: Path | str | None = None) -> Any:
    """Create and configure the `docbuild-llms-mcp` FastMCP instance."""
    try:
        from fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "fastmcp is required to run docbuild-llms-mcp. Install it with: uv sync --extra mcp"
        ) from exc

    resolved_root = Path(root_dir or os.environ.get("DOCBUILD_LLMS_ROOT", "."))
    store = DocsStore(resolved_root)
    mcp = FastMCP("docbuild-llms-mcp")

    @mcp.tool()
    def list_deliverables() -> list[dict[str, Any]]:
        """List available `llms.txt` deliverables in the configured root directory."""
        return store.list_deliverables()

    @mcp.tool()
    def get_llms_index(deliverable: str = ".") -> str:
        """Return the `llms.txt` index content for a deliverable."""
        return store.get_llms_index(deliverable)

    @mcp.tool()
    def read_doc_markdown(path: str) -> str:
        """Read a generated Markdown document safely within the root directory."""
        return store.read_doc_markdown(path)

    @mcp.tool()
    def search_docs(
        query: str,
        deliverable: str | None = None,
        max_results: int = 10,
    ) -> list[dict[str, Any]]:
        """Search generated Markdown files by keyword across titles, headings, and body."""
        return store.search_docs(query=query, deliverable=deliverable, max_results=max_results)

    return mcp


def main() -> None:
    """Run the `docbuild-llms-mcp` stdio server."""
    parser = argparse.ArgumentParser(description="Run the docbuild-llms-mcp server.")
    parser.add_argument(
        "--root",
        default=os.environ.get("DOCBUILD_LLMS_ROOT", "."),
        help="Root directory containing docbuild llms.txt and Markdown outputs.",
    )
    args = parser.parse_args()

    try:
        server = create_server(args.root)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    server.run()
