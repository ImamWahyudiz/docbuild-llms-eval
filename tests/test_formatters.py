"""Tests for multi-format output renderers and CLI format/export options."""

from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from click.testing import CliRunner

from docbuild_llms_eval.cli import main
from docbuild_llms_eval.evaluator import (
    AuditFinding,
    AuditReport,
    FileAuditResult,
    IndexAuditResult,
    OutputFormat,
    Severity,
    format_audit_report,
)


def _sample_report(tmp_path: Path) -> AuditReport:
    llms_path = tmp_path / "llms.txt"
    page_md = tmp_path / "guide.md"
    return AuditReport(
        target_dir=str(tmp_path),
        html_dir=str(tmp_path),
        index_result=IndexAuditResult(
            llms_txt_path=str(llms_path),
            exists=True,
            titles=["SLES Guide"],
            summaries=["Summary"],
            sections=["Files"],
            unique_urls=1,
            total_md_files=1,
            total_html_files=1,
            html_to_md_coverage=100.0,
            findings=[
                AuditFinding(
                    code="LLMS_BROKEN_FRAGMENT",
                    severity=Severity.WARNING,
                    message="Fragment '#missing' not found",
                    file_path=str(llms_path),
                    line=7,
                )
            ],
        ),
        file_results=[
            FileAuditResult(
                md_path=str(page_md),
                html_path=str(tmp_path / "guide.html"),
                html_tokens=200,
                md_tokens=80,
                token_savings_pct=60.0,
                findings=[
                    AuditFinding(
                        code="MD_RAW_HTML_TABLE",
                        severity=Severity.ERROR,
                        message="Raw <table> found | needs GFM",
                        file_path=str(page_md),
                    ),
                    AuditFinding(
                        code="HTML_MISSING_JSON_LD",
                        severity=Severity.INFO,
                        message="No JSON-LD block",
                        file_path=str(tmp_path / "guide.html"),
                    ),
                ],
            )
        ],
    )


def test_format_audit_report_all_formats(tmp_path: Path) -> None:
    """Verify all six OutputFormat renderers produce valid, well-formed output."""
    report = _sample_report(tmp_path)

    json_out = json.loads(format_audit_report(report, OutputFormat.JSON))
    assert json_out["target_dir"] == str(tmp_path)
    assert len(json_out["file_results"]) == 1
    assert json_out["error_count"] == 1
    assert json_out["warning_count"] == 1
    assert json_out["info_count"] == 1
    assert json_out["passed"] is False

    md_out = format_audit_report(report, OutputFormat.MARKDOWN)
    assert "# docbuild-llms-eval Audit Report" in md_out
    assert "FAIL" in md_out
    assert "Raw <table> found \\| needs GFM" in md_out
    assert "`guide.md`" in md_out

    sarif_out = json.loads(format_audit_report(report, OutputFormat.SARIF))
    assert sarif_out["version"] == "2.1.0"
    run = sarif_out["runs"][0]
    assert run["tool"]["driver"]["name"] == "docbuild-llms-eval"
    results = run["results"]
    assert len(results) == 3
    levels = {r["ruleId"]: r["level"] for r in results}
    assert levels == {
        "LLMS_BROKEN_FRAGMENT": "warning",
        "MD_RAW_HTML_TABLE": "error",
        "HTML_MISSING_JSON_LD": "note",
    }
    frag_res = next(r for r in results if r["ruleId"] == "LLMS_BROKEN_FRAGMENT")
    assert frag_res["locations"][0]["physicalLocation"]["region"]["startLine"] == 7

    csv_out = format_audit_report(report, OutputFormat.CSV)
    rows = list(csv.DictReader(io.StringIO(csv_out)))
    assert len(rows) == 3
    assert rows[0]["code"] == "LLMS_BROKEN_FRAGMENT"
    assert rows[0]["line"] == "7"
    assert rows[1]["severity"] == "error"

    junit_out = format_audit_report(report, OutputFormat.JUNIT)
    root = ET.fromstring(junit_out)
    assert root.tag == "testsuite"
    assert root.attrib["tests"] == "2"
    assert root.attrib["failures"] == "1"
    failures = root.findall(".//failure")
    assert len(failures) == 1
    assert failures[0].attrib["type"] == "MD_RAW_HTML_TABLE"

    term_out = format_audit_report(report, OutputFormat.TERMINAL)
    assert "FAIL" in term_out
    assert "MD_RAW_HTML_TABLE" in term_out


def test_cli_audit_formats_output_and_exports(tmp_path: Path) -> None:
    """Verify CLI `audit --format`, `--output`, `--export`, and `--json-out`."""
    (tmp_path / "llms.txt").write_text("# Doc\n\n> Summary\n\n## Files\n\n- [Page](page.md)\n")
    (tmp_path / "page.md").write_text("---\ntitle: Page\n---\n\n# Page\n\nHello world.\n")

    runner = CliRunner()

    res_json = runner.invoke(main, ["audit", str(tmp_path), "--format", "json"])
    assert res_json.exit_code == 0
    parsed = json.loads(res_json.output)
    assert parsed["index_result"]["exists"] is True

    res_sarif = runner.invoke(main, ["audit", str(tmp_path), "-f", "sarif"])
    assert res_sarif.exit_code == 0
    assert json.loads(res_sarif.output)["version"] == "2.1.0"

    res_md = runner.invoke(main, ["audit", str(tmp_path), "-f", "markdown"])
    assert res_md.exit_code == 0
    assert "# docbuild-llms-eval Audit Report" in res_md.output

    res_csv = runner.invoke(main, ["audit", str(tmp_path), "-f", "csv"])
    assert res_csv.exit_code == 0
    assert res_csv.output.startswith("severity,code,file_path,line,message")

    res_junit = runner.invoke(main, ["audit", str(tmp_path), "-f", "junit"])
    assert res_junit.exit_code == 0
    assert ET.fromstring(res_junit.output).tag == "testsuite"

    out_md = tmp_path / "out" / "audit.md"
    exp_sarif = tmp_path / "out" / "audit.sarif"
    exp_csv = tmp_path / "out" / "audit.csv"
    legacy_json = tmp_path / "out" / "legacy.json"

    res_multi = runner.invoke(
        main,
        [
            "audit",
            str(tmp_path),
            "-f",
            "markdown",
            "-o",
            str(out_md),
            "--export",
            f"sarif={exp_sarif}",
            "--export",
            f"csv={exp_csv}",
            "--json-out",
            str(legacy_json),
        ],
    )
    assert res_multi.exit_code == 0
    assert res_multi.output == ""
    assert out_md.exists() and "# docbuild-llms-eval Audit Report" in out_md.read_text()
    assert json.loads(exp_sarif.read_text())["version"] == "2.1.0"
    assert exp_csv.read_text().startswith("severity,code,file_path,line,message")
    assert json.loads(legacy_json.read_text())["target_dir"] == str(tmp_path.resolve())


def test_cli_audit_invalid_export_rejected(tmp_path: Path) -> None:
    """Verify invalid `--export` syntax, unknown format, or directory target exits with code 2."""
    runner = CliRunner()
    bad_syntax = runner.invoke(main, ["audit", str(tmp_path), "--export", "sarif_no_equals"])
    assert bad_syntax.exit_code == 2

    bad_fmt = runner.invoke(main, ["audit", str(tmp_path), "--export", "yaml=out.yaml"])
    assert bad_fmt.exit_code == 2

    bad_dir = runner.invoke(main, ["audit", str(tmp_path), "--export", f"sarif={tmp_path}"])
    assert bad_dir.exit_code == 2


def test_junit_multi_error_testcase_and_terminal_export_no_stdout_leak(tmp_path: Path) -> None:
    """Verify JUnit keeps failures <= tests and `--export terminal=...` does not leak to stdout."""
    multi_err_report = AuditReport(
        target_dir=str(tmp_path),
        index_result=IndexAuditResult(
            llms_txt_path=str(tmp_path / "llms.txt"),
            exists=True,
            findings=[
                AuditFinding(
                    code="LLMS_DUPLICATE_URL",
                    severity=Severity.ERROR,
                    message=f"Duplicate #{i}",
                    file_path=str(tmp_path / "llms.txt"),
                    line=i + 1,
                )
                for i in range(3)
            ],
        ),
    )
    root = ET.fromstring(format_audit_report(multi_err_report, OutputFormat.JUNIT))
    assert root.attrib["tests"] == "1"
    assert root.attrib["failures"] == "1"
    failures = root.findall(".//failure")
    assert len(failures) == 1
    assert "Duplicate #0" in (failures[0].text or "")
    assert "Duplicate #2" in (failures[0].text or "")

    (tmp_path / "llms.txt").write_text("# Doc\n\n> Summary\n\n## Files\n\n- [Page](page.md)\n")
    (tmp_path / "page.md").write_text("---\ntitle: Page\n---\n\n# Page\n\nHello.\n")
    term_file = tmp_path / "out" / "term.txt"

    runner = CliRunner()
    res = runner.invoke(
        main,
        ["audit", str(tmp_path), "-f", "json", "--export", f"terminal={term_file}"],
    )
    assert res.exit_code == 0
    parsed = json.loads(res.output)
    assert parsed["passed"] is True
    assert "PASS" in term_file.read_text(encoding="utf-8")


def test_cli_bench_formats(tmp_path: Path) -> None:
    """Verify CLI `bench --format json` and `--format markdown` outputs."""
    (tmp_path / "llms.txt").write_text(
        "# Docs\n\n> Overview\n\n## Files\n\n- [Zypper](zypper.md)\n"
    )
    (tmp_path / "zypper.md").write_text(
        "---\ntitle: Zypper\n---\n\n# Zypper\n\nRun zypper refresh.\n"
    )
    tasks_file = tmp_path / "tasks.yaml"
    tasks_file.write_text(
        "name: Mini Suite\n"
        "tasks:\n"
        "  - id: t1\n"
        "    question: How to run zypper refresh?\n"
        "    expected_doc: zypper.md\n"
        "    required_facts:\n"
        "      - zypper refresh\n"
    )
    scorecard = tmp_path / "scorecard.html"

    runner = CliRunner()
    res_json = runner.invoke(
        main,
        ["bench", str(tmp_path), "--tasks", str(tasks_file), "--out", str(scorecard), "-f", "json"],
    )
    assert res_json.exit_code == 0
    data = json.loads(res_json.output)
    assert data["suite_name"] == "Mini Suite"
    assert len(data["task_results"]) == 1

    res_md = runner.invoke(
        main,
        [
            "bench",
            str(tmp_path),
            "--tasks",
            str(tasks_file),
            "--out",
            str(scorecard),
            "-f",
            "markdown",
        ],
    )
    assert res_md.exit_code == 0
    assert "# AI-Readiness Scorecard — Mini Suite" in res_md.output
    assert "`t1`" in res_md.output
