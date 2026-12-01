"""Command-line interface for docbuild-llms-eval."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from docbuild_llms_eval import __version__
from docbuild_llms_eval.evaluator import AuditReport, Severity, audit_directory


def _render_audit_report(report: AuditReport, console: Console) -> None:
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

    all_findings = []
    if idx is not None:
        all_findings.extend(idx.findings)
    for fr in report.file_results:
        all_findings.extend(fr.findings)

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


@click.group()
@click.version_option(version=__version__, prog_name="docbuild-eval")
def main() -> None:
    """AI-Readiness Evaluator & MCP Testbed for docbuild llms.txt outputs."""


@main.command()
@click.argument(
    "target_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option(
    "--html-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Optional source HTML directory for silent-loss and token-savings checks.",
)
@click.option(
    "--json-out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Write machine-readable JSON audit report to this path.",
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Fail with non-zero exit code on warnings as well as errors.",
)
@click.option(
    "--only-md",
    is_flag=True,
    default=False,
    help="Skip HTML <link rel='alternate'/'index'> checks (matches docbuild --only-md).",
)
@click.option(
    "--exclude",
    "exclude_patterns",
    multiple=True,
    help="Glob pattern(s) of HTML files to exclude from coverage checks.",
)
def audit(
    target_dir: Path,
    html_dir: Path | None,
    json_out: Path | None,
    strict: bool,
    only_md: bool,
    exclude_patterns: tuple[str, ...],
) -> None:
    """Run Layer 1 structural, link, and silent-loss audit on docbuild output."""
    report = audit_directory(
        target_dir,
        html_dir=html_dir,
        only_md=only_md,
        exclude_patterns=exclude_patterns or None,
    )
    console = Console()
    _render_audit_report(report, console)

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    if report.error_count > 0 or (strict and report.warning_count > 0):
        sys.exit(1)


@main.command()
@click.option(
    "--root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
    help="Root directory containing docbuild llms.txt and Markdown outputs.",
)
def mcp(root: Path) -> None:
    """Start the Layer 2 docbuild-llms-mcp server."""
    from docbuild_llms_eval.mcp_server.server import create_server

    try:
        server = create_server(root)
    except RuntimeError as exc:
        click.echo(str(exc), err=True)
        sys.exit(1)

    server.run()


@main.command()
@click.argument(
    "target_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option(
    "--tasks",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="YAML or JSON benchmark task suite file.",
)
@click.option(
    "--html-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Optional source HTML directory for silent-loss and token-savings checks.",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("reports/scorecard.html"),
    show_default=True,
    help="Output path for the single-file HTML AI-Readiness Scorecard.",
)
@click.option(
    "--json-out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Optional path to write the JSON benchmark report.",
)
def bench(
    target_dir: Path,
    tasks: Path,
    html_dir: Path | None,
    out: Path,
    json_out: Path | None,
) -> None:
    """Run Layer 3 agentic navigation benchmark and generate HTML scorecard."""
    from docbuild_llms_eval.benchmark import (
        load_benchmark_suite,
        render_scorecard,
        run_benchmark,
    )

    suite = load_benchmark_suite(tasks)
    report = run_benchmark(target_dir, suite, html_dir=html_dir)
    render_scorecard(report, output_path=out)

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    console = Console()
    summary = Table(title=f"AI-Readiness Scorecard — {report.suite_name}")
    summary.add_column("Metric")
    summary.add_column("Value", justify="right")
    summary.add_row("Grade", f"[bold]{report.grade}[/bold]")
    summary.add_row("Composite Score", f"{report.score:.1f} / 100")
    summary.add_row("Navigation Accuracy", f"{report.navigation_accuracy_pct:.1f}%")
    summary.add_row("Avg Hops", f"{report.avg_hops:.2f}")
    sav = (
        f"{report.avg_token_savings_pct:.1f}%"
        if report.avg_token_savings_pct is not None
        else "n/a"
    )
    summary.add_row("Avg Token Savings", sav)
    summary.add_row("Scorecard HTML", str(out))
    console.print(summary)
