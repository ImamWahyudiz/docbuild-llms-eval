from pathlib import Path

import pytest
from click.testing import CliRunner

from docbuild_llms_eval.cli import main
from docbuild_llms_eval.mcp_server import DocsStore, create_server

FIXTURES = Path(__file__).parent / "fixtures"


def test_list_deliverables_finds_fixtures() -> None:
    """Test that list_deliverables finds expected fixture deliverables."""
    store = DocsStore(FIXTURES)
    items = store.list_deliverables()
    names = {item["deliverable"] for item in items}
    assert {"docbook", "antora", "broken"}.issubset(names)


def test_get_llms_index_and_traversal_rejection() -> None:
    """Test getting llms index content and rejection of path traversal."""
    store = DocsStore(FIXTURES)
    content = store.get_llms_index("docbook")
    assert "SLES 16.1 Documentation" in content
    with pytest.raises(ValueError):
        store.get_llms_index("../")


def test_read_doc_markdown_and_docs_prefix(tmp_path: Path) -> None:
    """Test reading markdown docs and handling /docs/ prefix."""
    store = DocsStore(FIXTURES)
    md = store.read_doc_markdown("docbook/index.md")
    assert "snapper" in md.lower()

    docs_dir = tmp_path / "docs"
    target = docs_dir / "en-us" / "index.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Nested")

    nested_store = DocsStore(docs_dir)
    assert nested_store.read_doc_markdown("/docs/en-us/index.md") == "# Nested"


def test_path_traversal_symlink_escape_and_non_md_rejected(
    tmp_path: Path,
) -> None:
    """Test that path traversal, symlink escapes, and non-md files are rejected."""
    outside = tmp_path / "secret.md"
    outside.write_text("secret")

    root = tmp_path / "root"
    root.mkdir()
    (root / "escape.md").symlink_to(outside)

    store = DocsStore(root)
    with pytest.raises(ValueError):
        store.read_doc_markdown("../../etc/passwd")
    with pytest.raises(ValueError):
        store.read_doc_markdown("/etc/passwd")
    with pytest.raises(ValueError):
        store.read_doc_markdown("escape.md")

    fixture_store = DocsStore(FIXTURES)
    with pytest.raises(ValueError):
        fixture_store.read_doc_markdown("docbook/index.html")


def test_search_docs_returns_ranked_results() -> None:
    """Test that search_docs returns ranked search results."""
    store = DocsStore(FIXTURES)
    hits = store.search_docs("snapper", deliverable="docbook")
    assert len(hits) >= 1
    assert "docbook/" in hits[0]["path"]
    assert hits[0]["score"] > 0
    assert "snippet" in hits[0]


def test_create_server_and_mcp_cli_help() -> None:
    """Test creating the MCP server and verifying CLI mcp help output."""
    server = create_server(FIXTURES)
    assert server.name == "docbuild-llms-mcp"

    runner = CliRunner()
    result = runner.invoke(main, ["mcp", "--help"])
    assert result.exit_code == 0
    assert "--root" in result.output
