from __future__ import annotations

from pathlib import Path

from docbuild_llms_eval.benchmark import run_benchmark
from docbuild_llms_eval.benchmark.tasks import BenchmarkSuite, BenchmarkTask
from docbuild_llms_eval.evaluator import audit_directory, audit_index


def test_broken_fragment_detected_and_valid_passes(tmp_path: Path) -> None:
    """Test that broken fragment is detected while valid fragments pass."""
    page_md = tmp_path / "page.md"
    page_md.write_text(
        '---\ntitle: Page\n---\n\n# Page\n\n<a id="valid"></a>\n\n## Details\n\nBody text here.\n'
    )
    llms_txt = tmp_path / "llms.txt"
    llms_txt.write_text(
        "# Doc\n\n> Summary\n\n## Files\n\n- [Valid](page.md#valid)\n- [Missing](page.md#nope)\n"
    )
    res = audit_index(tmp_path)
    codes = {f.code for f in res.findings}
    assert "LLMS_BROKEN_FRAGMENT" in codes
    broken_findings = [f for f in res.findings if f.code == "LLMS_BROKEN_FRAGMENT"]
    assert len(broken_findings) == 1
    assert "nope" in broken_findings[0].message


def test_exclude_patterns_and_html_uncovered(tmp_path: Path) -> None:
    """Test that exclude patterns correctly cover HTML files and remove HTML_UNCOVERED."""
    (tmp_path / "llms.txt").write_text("# Doc\n\n> Summary\n\n## Files\n\n- [Index](index.md)\n")
    (tmp_path / "index.md").write_text("---\ntitle: Index\n---\n\n# Index\n\nContent here.\n")
    (tmp_path / "index.html").write_text("<html><body><h1>Index</h1></body></html>")
    (tmp_path / "rh-history.html").write_text("<html><body><h1>History</h1></body></html>")

    res_unfiltered = audit_index(tmp_path, html_dir=tmp_path)
    assert res_unfiltered.html_to_md_coverage == 50.0
    assert "HTML_UNCOVERED" in {f.code for f in res_unfiltered.findings}

    res_filtered = audit_index(tmp_path, html_dir=tmp_path, exclude_patterns=["rh-*.html"])
    assert res_filtered.html_to_md_coverage == 100.0
    assert "HTML_UNCOVERED" not in {f.code for f in res_filtered.findings}


def test_only_md_suppresses_missing_alternate_link(tmp_path: Path) -> None:
    """Test that only_md=True suppresses HTML_MISSING_ALTERNATE_LINK."""
    (tmp_path / "page.html").write_text(
        "<html><head><title>P</title></head><body><h1>P</h1><p>Text</p></body></html>"
    )
    (tmp_path / "page.md").write_text("---\ntitle: P\n---\n\n# P\n\nText here.\n")
    (tmp_path / "llms.txt").write_text("# P\n\n> Summary\n\n## Files\n\n- [P](page.md)\n")

    r1 = audit_directory(tmp_path, html_dir=tmp_path, only_md=False)
    codes1 = {f.code for fr in r1.file_results for f in fr.findings}
    assert "HTML_MISSING_ALTERNATE_LINK" in codes1

    r2 = audit_directory(tmp_path, html_dir=tmp_path, only_md=True)
    codes2 = {f.code for fr in r2.file_results for f in fr.findings}
    assert "HTML_MISSING_ALTERNATE_LINK" not in codes2


def test_heading_loss_empty_heading_suse_boilerplate_and_json_ld(tmp_path: Path) -> None:
    """Test heading loss, empty headings, table loss, boilerplate, and JSON-LD fields."""
    (tmp_path / "page.html").write_text(
        '<html><head><script type="application/ld+json">{"@type":"TechArticle"}</script></head>'
        "<body><h1>Heading</h1><table><thead><tr><th>A</th></tr></thead><tbody>"
        "<tr><td>1</td></tr></tbody></table></body></html>"
    )
    (tmp_path / "page.md").write_text("---\ntitle: P\n---\n\n## \n\nJump to content\n")
    (tmp_path / "llms.txt").write_text("# P\n\n## Files\n\n- [P](page.md)\n")

    r = audit_directory(tmp_path, html_dir=tmp_path)
    assert "LLMS_MISSING_SECTION" in {f.code for f in r.index_result.findings}
    file_codes = {f.code for fr in r.file_results for f in fr.findings}
    assert {
        "SILENT_LOSS_HEADING",
        "MD_EMPTY_HEADING",
        "SILENT_LOSS_TABLE",
        "MD_BOILERPLATE_LEAK",
        "HTML_MISSING_JSON_LD_FIELD",
    }.issubset(file_codes)


def test_benchmark_hop2_fallback_and_failed_task_selected_doc(tmp_path: Path) -> None:
    """Test benchmark execution for Hop 2 fallback and failed task selection."""
    (tmp_path / "llms.txt").write_text(
        "# Docs\n\n> General overview\n\n## Files\n\n"
        "- [Overview](overview.md)\n"
        "- [Zypper](zypper.md)\n"
    )
    (tmp_path / "overview.md").write_text("---\ntitle: Overview\n---\n\nGeneral intro.\n")
    (tmp_path / "zypper.md").write_text(
        "---\ntitle: Zypper\n---\n\nRun zypper refresh to update repos.\n"
    )

    suite = BenchmarkSuite(
        name="Test Suite",
        tasks=[
            BenchmarkTask(
                id="t_hop2",
                question="How do I update repos with refresh?",
                expected_doc="zypper.md",
                required_facts=["zypper refresh"],
            ),
            BenchmarkTask(
                id="t_fail",
                question="Completely unrelated nonexistent topic",
                expected_doc="missing.md",
                required_facts=["nope"],
            ),
        ],
    )

    report = run_benchmark(tmp_path, suite)
    assert report.task_results[0].passed is True
    assert report.task_results[0].hops == 2
    assert report.task_results[1].passed is False


def test_silent_loss_table_rows_detected(tmp_path: Path) -> None:
    """Test that a GFM table with header+separator only triggers SILENT_LOSS_TABLE_ROWS."""
    (tmp_path / "tbl.html").write_text(
        '<html><head><link rel="alternate" type="text/markdown" href="tbl.md">'
        '<link rel="index" type="text/plain" href="llms.txt"></head>'
        "<body><table><thead><tr><th>A</th><th>B</th></tr></thead>"
        "<tbody><tr><td>1</td><td>2</td></tr></tbody></table></body></html>",
        encoding="utf-8",
    )
    (tmp_path / "tbl.md").write_text(
        "---\ntitle: Table\n---\n\n# Table\n\n| A | B |\n| --- | --- |\n",
        encoding="utf-8",
    )
    (tmp_path / "llms.txt").write_text(
        "# Doc\n\n> Summary\n\n## Files\n\n- [Table](tbl.md)\n",
        encoding="utf-8",
    )

    report = audit_directory(tmp_path, html_dir=tmp_path)
    file_codes = {f.code for fr in report.file_results for f in fr.findings}
    assert "SILENT_LOSS_TABLE_ROWS" in file_codes
