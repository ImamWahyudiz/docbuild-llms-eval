from pathlib import Path

from docbuild_llms_eval.evaluator import (
    Severity,
    audit_index,
    resolve_entry_path,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_docbook_fixture_passes() -> None:
    """Test that the docbook fixture passes all audits."""
    result = audit_index(FIXTURES / "docbook", html_dir=FIXTURES / "docbook")
    assert result.exists is True
    assert result.total_md_files == 2
    assert result.total_html_files == 2
    assert result.html_to_md_coverage == 100.0
    assert result.duplicate_urls == []
    assert result.broken_links == []
    assert not [f for f in result.findings if f.severity in (Severity.ERROR, Severity.WARNING)]


def test_antora_fixture_passes() -> None:
    """Test that the antora fixture passes all audits."""
    result = audit_index(FIXTURES / "antora", html_dir=FIXTURES / "antora")
    assert result.exists is True
    assert result.total_md_files == 1
    assert result.total_html_files == 1
    assert result.html_to_md_coverage == 100.0
    assert not [f for f in result.findings if f.severity in (Severity.ERROR, Severity.WARNING)]


def test_broken_fixture_detects_all_index_issues() -> None:
    """Test that the broken fixture detects all expected index issues."""
    result = audit_index(FIXTURES / "broken", html_dir=FIXTURES / "broken")
    codes = {f.code for f in result.findings}
    assert "LLMS_DUPLICATE_HEADER" in codes
    assert "LLMS_DUPLICATE_URL" in codes
    assert "LLMS_EMPTY_TITLE" in codes
    assert "LLMS_BROKEN_LINK" in codes
    assert "LLMS_NOISE_ENTRY" in codes
    assert "index.md" in result.duplicate_urls
    assert "does-not-exist.md" in result.broken_links


def test_missing_llms_txt(tmp_path: Path) -> None:
    """Test audit behavior when llms.txt is missing."""
    result = audit_index(tmp_path)
    assert result.exists is False
    assert [f.code for f in result.findings] == ["LLMS_MISSING"]


def test_resolve_leading_docs_prefix_and_fragments(tmp_path: Path) -> None:
    """Test resolving leading docs prefix, fragments, and external URLs."""
    docs_dir = tmp_path / "docs"
    md_file = docs_dir / "en-us" / "sles" / "index.md"
    md_file.parent.mkdir(parents=True, exist_ok=True)
    md_file.write_text("# Hi")
    llms_txt = docs_dir / "llms.txt"
    llms_txt.write_text(
        "# Index\n\n> Summary\n\n## Files\n\n- [Guide](/docs/en-us/sles/index.md#sec)\n"
    )
    result = audit_index(tmp_path)
    assert result.exists is True
    assert result.broken_links == []
    assert result.total_md_files == 1
    assert resolve_entry_path("https://example.com/a.md", docs_dir, tmp_path) is None


def test_symlinks_not_double_counted_and_dangling_detected(tmp_path: Path) -> None:
    """Test that valid symlinks are not double counted and dangling ones are detected."""
    real_md = tmp_path / "article.md"
    real_md.write_text("# Article")
    (tmp_path / "index.md").symlink_to(real_md)
    (tmp_path / "broken.md").symlink_to(tmp_path / "missing.md")
    llms_txt = tmp_path / "llms.txt"
    llms_txt.write_text("# Index\n\n- [Index](index.md)\n")
    result = audit_index(tmp_path)
    assert result.total_md_files == 1
    assert "LLMS_BROKEN_SYMLINK" in {f.code for f in result.findings}
