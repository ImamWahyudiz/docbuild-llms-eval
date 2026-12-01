"""Tests for Day 3 regression fixes and new features."""

from pathlib import Path

import pytest

from docbuild_llms_eval.benchmark.runner import (
    BenchmarkSuite,
    BenchmarkTask,
    run_benchmark,
)
from docbuild_llms_eval.evaluator.content_audit import audit_directory
from docbuild_llms_eval.evaluator.index_audit import audit_index
from docbuild_llms_eval.mcp_server.server import DocsStore


def test_pr833_non_mirrored_pairing_and_custom_prefix(tmp_path: Path) -> None:
    """Verify non-mirrored pairing, custom prefix, and silent loss code block detection."""
    html_dir = tmp_path / "html_build" / "DC-SLES-compose"
    html_dir.mkdir(parents=True)
    alt1 = "/llms_out/en-us/sles/16.1/SLES-compose/index.md"
    (html_dir / "index.html").write_text(
        "<!DOCTYPE html><html><head>"
        f'<link rel="alternate" type="text/markdown" href="{alt1}">'
        '<link rel="alternate" type="text/markdown" href="/llms_out/llms.txt">'
        "</head><body><main><pre><code>docker compose up</code></pre></main></body></html>",
        encoding="utf-8",
    )

    llms_out = tmp_path / "llms_out"
    md_file = llms_out / "en-us" / "sles" / "16.1" / "SLES-compose" / "index.md"
    md_file.parent.mkdir(parents=True, exist_ok=True)
    md_file.write_text(
        "---\ntitle: Compose\n---\n\n# Compose\n\nNo code block here.\n",
        encoding="utf-8",
    )
    llms_txt_line = "- [Compose](/llms_out/en-us/sles/16.1/SLES-compose/index.md)\n"
    (llms_out / "llms.txt").write_text(
        f"# Compose\n\n> Summary\n\n## Files\n\n{llms_txt_line}",
        encoding="utf-8",
    )

    report = audit_directory(llms_out, html_dir=tmp_path / "html_build")
    assert report.index_result.html_to_md_coverage == 100.0
    assert report.index_result.broken_links == []
    assert "SILENT_LOSS_CODE_BLOCK" in {f.code for fr in report.file_results for f in fr.findings}


def test_llms_txt_root_escape_rejected(tmp_path: Path) -> None:
    """Verify llms.txt root escape paths are detected as broken links."""
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside", encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    (target / "llms.txt").write_text(
        "- [Escape](../outside.md)\n",
        encoding="utf-8",
    )

    res = audit_index(target)
    assert "../outside.md" in res.broken_links


def test_blockquote_code_block_headerless_table_and_antora_chrome(
    tmp_path: Path,
) -> None:
    """Verify handling of blockquote code blocks, headerless tables, and Antora chrome."""
    html = tmp_path / "page.html"
    html_content = (
        '<main><article class="doc">'
        '<div class="toolbar"><pre><code>ignored</code></pre></div>'
        '<aside class="toc sidebar"><table><tr><td>ignored</td></tr></table></aside>'
        '<div class="admonitionblock note"><table><tr><td class="content">'
        "<pre><code>inside</code></pre></td></tr></table></div>"
        "<table><tr><td>cell1</td><td>cell2</td></tr></table>"
        "</article></main>"
    )
    html.write_text(html_content, encoding="utf-8")

    md = tmp_path / "page.md"
    md.write_text(
        "---\ntitle: Page\n---\n\n"
        "> [!NOTE]\n> ```\n> inside\n> ```\n\n"
        "|  |  |\n| --- | --- |\n| cell1 | cell2 |\n",
        encoding="utf-8",
    )
    (tmp_path / "llms.txt").write_text(
        "# Index\n\n- [Page](page.md)\n",
        encoding="utf-8",
    )

    report = audit_directory(tmp_path, html_dir=tmp_path)
    assert report.error_count == 0
    assert report.passed is True


def test_mcp_fragment_absolute_path_and_search_fences(tmp_path: Path) -> None:
    """Verify MCP fragment handling, absolute path checks, and comment-ignored search fences."""
    md = tmp_path / "guide.md"
    md_content = (
        "---\ntitle: Guide\n---\n\n"
        "```bash\n# zypper comment\nzypper ref\n```\n\n"
        "Real body text about snapper.\n"
    )
    md.write_text(md_content, encoding="utf-8")

    store = DocsStore(tmp_path)
    assert "snapper" in store.read_doc_markdown("guide.md#sec")

    with pytest.raises(ValueError):
        store.get_llms_index("/etc")

    hits = store.search_docs("zypper")
    assert len(hits) == 1
    assert hits[0]["score"] == 2
    assert "zypper" in hits[0]["snippet"].lower()


def test_benchmark_nested_docs_relative_link_and_missing_index_cap(
    tmp_path: Path,
) -> None:
    """Verify benchmark runner with nested docs, relative links, and missing llms.txt rating cap."""
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "index.md").write_text(
        "---\ntitle: Snapper\n---\n\nsnapper list\n",
        encoding="utf-8",
    )
    (docs / "llms.txt").write_text(
        "# Guide\n\n> Snapper guide\n\n## Files\n\n- [Snapper Guide](index.md)\n",
        encoding="utf-8",
    )

    suite = BenchmarkSuite(
        name="Nested",
        tasks=[
            BenchmarkTask(
                id="t1",
                question="snapper list",
                expected_doc="index.md",
                required_facts=["snapper list"],
            )
        ],
    )
    report = run_benchmark(tmp_path, suite)
    assert report.task_results[0].passed is True
    assert report.task_results[0].hops == 1

    (docs / "llms.txt").unlink()
    report2 = run_benchmark(tmp_path, suite)
    assert report2.grade != "A"
    assert report2.score <= 70.0
