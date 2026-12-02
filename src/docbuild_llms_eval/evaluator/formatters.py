"""Multi-format output renderers for Layer 1 audit reports."""

from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from enum import StrEnum
from pathlib import Path

from rich.console import Console
from rich.table import Table

from docbuild_llms_eval import __version__
from docbuild_llms_eval.evaluator.models import AuditFinding, AuditReport, Severity


class OutputFormat(StrEnum):
    """Supported output formats for Layer 1 audit reports."""

    TERMINAL = "terminal"
    JSON = "json"
    MARKDOWN = "markdown"
    SARIF = "sarif"
    CSV = "csv"
    JUNIT = "junit"


def _relative_display_path(raw_path: str | None, target_dir: str) -> str:
    """Return a path relative to `target_dir` when possible, falling back to `raw_path`."""
    if not raw_path:
        return "-"
    try:
        return Path(raw_path).relative_to(Path(target_dir)).as_posix()
    except ValueError:
        return raw_path


def _collect_all_findings(report: AuditReport) -> list[AuditFinding]:
    """Collect all findings across index and file results in report order."""
    findings: list[AuditFinding] = []
    if report.index_result is not None:
        findings.extend(report.index_result.findings)
    for fr in report.file_results:
        findings.extend(fr.findings)
    return findings


def render_terminal_report(report: AuditReport, console: Console) -> None:
    """Render a Rich terminal summary for a Layer 1 audit report."""
    idx = report.index_result
    if idx is not None:
        cov = f"{idx.html_to_md_coverage:.1f}%" if idx.html_to_md_coverage is not None else "n/a"
        console.print(
            f"[bold]Index:[/bold] {idx.llms_txt_path} "
            f"(exists={idx.exists}, entries={len(idx.entries)}, "
            f"unique_urls={idx.unique_urls}, md_files={idx.total_md_files}, coverage={cov})"
        )

    if report.file_results:
        file_table = Table(title="Markdown Files")
        file_table.add_column("File", overflow="fold")
        file_table.add_column("MD Tokens", justify="right")
        file_table.add_column("HTML Tokens", justify="right")
        file_table.add_column("Savings", justify="right")
        file_table.add_column("Findings", justify="right")

        target_root = Path(report.target_dir)
        for fr in report.file_results:
            try:
                rel = str(Path(fr.md_path).relative_to(target_root))
            except ValueError:
                rel = fr.md_path
            html_tok = str(fr.html_tokens) if fr.html_tokens is not None else "-"
            sav = f"{fr.token_savings_pct:.1f}%" if fr.token_savings_pct is not None else "-"
            file_table.add_row(rel, str(fr.md_tokens), html_tok, sav, str(len(fr.findings)))
        console.print(file_table)

    all_findings = _collect_all_findings(report)
    if all_findings:
        find_table = Table(title="Audit Findings")
        find_table.add_column("Severity")
        find_table.add_column("Code")
        find_table.add_column("Location", overflow="fold")
        find_table.add_column("Message", overflow="fold")

        for finding in all_findings:
            style = {
                Severity.ERROR: "red",
                Severity.WARNING: "yellow",
                Severity.INFO: "cyan",
            }[finding.severity]
            loc = finding.file_path or "-"
            if finding.line is not None:
                loc = f"{loc}:{finding.line}"
            find_table.add_row(
                f"[{style}]{finding.severity.value.upper()}[/{style}]",
                finding.code,
                loc,
                finding.message,
            )
        console.print(find_table)

    status = "[green]PASS[/green]" if report.passed else "[red]FAIL[/red]"
    console.print(
        f"Result: {status} — "
        f"{report.error_count} error(s), {report.warning_count} warning(s), "
        f"{report.info_count} info"
    )


def _escape_md_cell(value: str) -> str:
    """Escape pipe characters and newlines for GFM table cells."""
    return value.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ")


def _format_markdown(report: AuditReport) -> str:
    """Render an `AuditReport` as GitHub-Flavored Markdown."""
    status = "PASS" if report.passed else "FAIL"
    lines: list[str] = [
        "# docbuild-llms-eval Audit Report",
        "",
        f"- **Status:** {status}",
        f"- **Target:** `{report.target_dir}`",
        f"- **Errors:** {report.error_count} | **Warnings:** {report.warning_count} | "
        f"**Info:** {report.info_count}",
    ]

    idx = report.index_result
    if idx is not None:
        cov = f"{idx.html_to_md_coverage:.1f}%" if idx.html_to_md_coverage is not None else "n/a"
        lines.append(
            f"- **Index:** `{idx.llms_txt_path}` "
            f"(exists={idx.exists}, entries={len(idx.entries)}, "
            f"unique_urls={idx.unique_urls}, md_files={idx.total_md_files}, coverage={cov})"
        )

    if report.file_results:
        lines.extend(
            [
                "",
                "## Markdown Files",
                "",
                "| File | MD Tokens | HTML Tokens | Savings | Findings |",
                "| :--- | ---: | ---: | ---: | ---: |",
            ]
        )
        for fr in report.file_results:
            rel = _escape_md_cell(_relative_display_path(fr.md_path, report.target_dir))
            html_tok = str(fr.html_tokens) if fr.html_tokens is not None else "-"
            sav = f"{fr.token_savings_pct:.1f}%" if fr.token_savings_pct is not None else "-"
            lines.append(f"| `{rel}` | {fr.md_tokens} | {html_tok} | {sav} | {len(fr.findings)} |")

    all_findings = _collect_all_findings(report)
    if all_findings:
        lines.extend(
            [
                "",
                "## Audit Findings",
                "",
                "| Severity | Code | Location | Message |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for finding in all_findings:
            loc = _relative_display_path(finding.file_path, report.target_dir)
            if finding.line is not None and loc != "-":
                loc = f"{loc}:{finding.line}"
            lines.append(
                f"| {finding.severity.value.upper()} | `{_escape_md_cell(finding.code)}` | "
                f"`{_escape_md_cell(loc)}` | {_escape_md_cell(finding.message)} |"
            )

    lines.append("")
    return "\n".join(lines)


def _format_sarif(report: AuditReport) -> str:
    """Render an `AuditReport` as a SARIF 2.1.0 JSON document."""
    severity_to_level = {
        Severity.ERROR: "error",
        Severity.WARNING: "warning",
        Severity.INFO: "note",
    }

    rules_by_id: dict[str, dict[str, object]] = {}
    results: list[dict[str, object]] = []

    for finding in _collect_all_findings(report):
        level = severity_to_level[finding.severity]
        if finding.code not in rules_by_id:
            rules_by_id[finding.code] = {
                "id": finding.code,
                "shortDescription": {"text": finding.code},
                "defaultConfiguration": {"level": level},
            }

        result_entry: dict[str, object] = {
            "ruleId": finding.code,
            "level": level,
            "message": {"text": finding.message},
        }
        if finding.file_path:
            uri = _relative_display_path(finding.file_path, report.target_dir)
            artifact_loc: dict[str, object] = {"uri": uri}
            if uri == Path(finding.file_path).as_posix():
                artifact_loc["uri"] = finding.file_path
            physical_loc: dict[str, object] = {"artifactLocation": artifact_loc}
            if finding.line is not None:
                physical_loc["region"] = {"startLine": finding.line}
            result_entry["locations"] = [{"physicalLocation": physical_loc}]
        results.append(result_entry)

    sarif_doc = {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "docbuild-llms-eval",
                        "version": __version__,
                        "rules": list(rules_by_id.values()),
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif_doc, indent=2) + "\n"


def _format_csv(report: AuditReport) -> str:
    """Render all findings in an `AuditReport` as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["severity", "code", "file_path", "line", "message"])
    for finding in _collect_all_findings(report):
        writer.writerow(
            [
                finding.severity.value,
                finding.code,
                _relative_display_path(finding.file_path, report.target_dir)
                if finding.file_path
                else "",
                finding.line if finding.line is not None else "",
                finding.message,
            ]
        )
    return buf.getvalue()


def _build_junit_testcase(
    suite_el: ET.Element,
    classname: str,
    name: str,
    findings: list[AuditFinding],
) -> int:
    """Append a JUnit `<testcase>` element and return 1 if any error occurred, else 0."""
    tc = ET.SubElement(suite_el, "testcase", classname=classname, name=name)
    errors = [f for f in findings if f.severity == Severity.ERROR]
    non_errors = [f for f in findings if f.severity != Severity.ERROR]

    if errors:
        summary_msg = (
            errors[0].message
            if len(errors) == 1
            else f"{len(errors)} error(s): {errors[0].message}"
        )
        fail_el = ET.SubElement(tc, "failure", type=errors[0].code, message=summary_msg)
        error_lines: list[str] = []
        for err in errors:
            loc = (
                f"{err.file_path}:{err.line}"
                if err.file_path and err.line
                else (err.file_path or "")
            )
            error_lines.append(f"[{err.code}] {err.message}" + (f" ({loc})" if loc else ""))
        fail_el.text = "\n".join(error_lines)

    if non_errors:
        sys_out = ET.SubElement(tc, "system-out")
        sys_out.text = "\n".join(
            f"[{f.severity.value.upper()}] {f.code}: {f.message}" for f in non_errors
        )

    return 1 if errors else 0


def _format_junit(report: AuditReport) -> str:
    """Render an `AuditReport` as JUnit XML."""
    suite = ET.Element("testsuite", name="docbuild-llms-eval")
    total_tests = 0
    total_failures = 0

    if report.index_result is not None:
        total_tests += 1
        total_failures += _build_junit_testcase(
            suite,
            "docbuild_llms_eval.index",
            _relative_display_path(report.index_result.llms_txt_path, report.target_dir),
            report.index_result.findings,
        )

    for fr in report.file_results:
        total_tests += 1
        total_failures += _build_junit_testcase(
            suite,
            "docbuild_llms_eval.content",
            _relative_display_path(fr.md_path, report.target_dir),
            fr.findings,
        )

    suite.set("tests", str(total_tests))
    suite.set("failures", str(total_failures))
    suite.set("errors", "0")

    ET.indent(suite, space="  ")
    xml_body = ET.tostring(suite, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_body}\n'


def format_audit_report(report: AuditReport, fmt: OutputFormat) -> str:
    """Format a Layer 1 `AuditReport` into the requested `OutputFormat`."""
    match fmt:
        case OutputFormat.JSON:
            return report.model_dump_json(indent=2) + "\n"
        case OutputFormat.MARKDOWN:
            return _format_markdown(report)
        case OutputFormat.SARIF:
            return _format_sarif(report)
        case OutputFormat.CSV:
            return _format_csv(report)
        case OutputFormat.JUNIT:
            return _format_junit(report)
        case OutputFormat.TERMINAL:
            console = Console(
                file=io.StringIO(),
                record=True,
                force_terminal=False,
                width=120,
            )
            render_terminal_report(report, console)
            return console.export_text()
