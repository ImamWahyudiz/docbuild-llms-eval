"""Command-line interface for docbuild-llms-eval."""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from docbuild_llms_eval import __version__
from docbuild_llms_eval.evaluator import (
    OutputFormat,
    audit_directory,
    format_audit_report,
    render_terminal_report,
)


def _parse_export_specs(export_specs: tuple[str, ...]) -> list[tuple[OutputFormat, Path]]:
    """Parse `FORMAT=PATH` export specifications and validate format names."""
    parsed: list[tuple[OutputFormat, Path]] = []
    valid_names = {f.value: f for f in OutputFormat}
    for spec in export_specs:
        if "=" not in spec:
            raise click.BadParameter(
                f"Expected FORMAT=PATH for --export, got {spec!r}.",
                param_hint="'--export'",
            )
        fmt_raw, path_raw = spec.split("=", 1)
        fmt_key = fmt_raw.strip().lower()
        if fmt_key not in valid_names:
            choices = ", ".join(valid_names)
            raise click.BadParameter(
                f"Unknown export format {fmt_raw!r}; choose from {choices}.",
                param_hint="'--export'",
            )
        cleaned_path = path_raw.strip()
        if not cleaned_path:
            raise click.BadParameter(
                f"Missing output path in --export {spec!r}.",
                param_hint="'--export'",
            )
        out_path = Path(cleaned_path)
        if out_path.is_dir():
            raise click.BadParameter(
                f"Export path {cleaned_path!r} is a directory.",
                param_hint="'--export'",
            )
        parsed.append((valid_names[fmt_key], out_path))
    return parsed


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
    "-f",
    "--format",
    "output_format",
    type=click.Choice([f.value for f in OutputFormat], case_sensitive=False),
    default=OutputFormat.TERMINAL.value,
    show_default=True,
    help="Output format for the audit report.",
)
@click.option(
    "-o",
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Write the formatted --format output to this file instead of stdout.",
)
@click.option(
    "--export",
    "export_specs",
    multiple=True,
    help="Additional FORMAT=PATH export(s), e.g. --export sarif=report.sarif.",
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
    output_format: str,
    output_path: Path | None,
    export_specs: tuple[str, ...],
    json_out: Path | None,
    strict: bool,
    only_md: bool,
    exclude_patterns: tuple[str, ...],
) -> None:
    """Run Layer 1 structural, link, and silent-loss audit on docbuild output."""
    fmt = OutputFormat(output_format.lower())
    exports = _parse_export_specs(export_specs)

    report = audit_directory(
        target_dir,
        html_dir=html_dir,
        only_md=only_md,
        exclude_patterns=exclude_patterns or None,
    )

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(format_audit_report(report, fmt), encoding="utf-8")
    elif fmt == OutputFormat.TERMINAL:
        render_terminal_report(report, Console())
    else:
        click.echo(format_audit_report(report, fmt), nl=False)

    for exp_fmt, exp_path in exports:
        exp_path.parent.mkdir(parents=True, exist_ok=True)
        exp_path.write_text(format_audit_report(report, exp_fmt), encoding="utf-8")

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
@click.option(
    "-f",
    "--format",
    "output_format",
    type=click.Choice(["terminal", "json", "markdown", "csv"], case_sensitive=False),
    default="terminal",
    show_default=True,
    help="Stdout format for the benchmark summary.",
)
def bench(
    target_dir: Path,
    tasks: Path,
    html_dir: Path | None,
    out: Path,
    json_out: Path | None,
    output_format: str,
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

    fmt = output_format.lower()
    sav = (
        f"{report.avg_token_savings_pct:.1f}%"
        if report.avg_token_savings_pct is not None
        else "n/a"
    )
    if fmt == "json":
        click.echo(report.model_dump_json(indent=2))
    elif fmt == "markdown":
        lines = [
            f"# AI-Readiness Scorecard — {report.suite_name}",
            "",
            "| Metric | Value |",
            "| :--- | ---: |",
            f"| Grade | **{report.grade}** |",
            f"| Composite Score | {report.score:.1f} / 100 |",
            f"| Navigation Accuracy | {report.navigation_accuracy_pct:.1f}% |",
            f"| Avg Hops | {report.avg_hops:.2f} |",
            f"| Avg Token Savings | {sav} |",
            f"| Scorecard HTML | `{out}` |",
            "",
            "## Task Results",
            "",
            "| Task ID | Passed | Hops | Expected Doc | Selected Doc |",
            "| :--- | :---: | ---: | :--- | :--- |",
        ]
        for tr in report.task_results:
            sel = tr.selected_doc or "-"
            lines.append(
                f"| `{tr.task_id}` | {'PASS' if tr.passed else 'FAIL'} | {tr.hops} | "
                f"`{tr.expected_doc}` | `{sel}` |"
            )
        click.echo("\n".join(lines))
    elif fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["task_id", "passed", "hops", "expected_doc", "selected_doc"])
        for tr in report.task_results:
            writer.writerow(
                [tr.task_id, tr.passed, tr.hops, tr.expected_doc, tr.selected_doc or ""]
            )
        click.echo(buf.getvalue(), nl=False)
    else:
        console = Console()
        summary = Table(title=f"AI-Readiness Scorecard — {report.suite_name}")
        summary.add_column("Metric")
        summary.add_column("Value", justify="right")
        summary.add_row("Grade", f"[bold]{report.grade}[/bold]")
        summary.add_row("Composite Score", f"{report.score:.1f} / 100")
        summary.add_row("Navigation Accuracy", f"{report.navigation_accuracy_pct:.1f}%")
        summary.add_row("Avg Hops", f"{report.avg_hops:.2f}")
        summary.add_row("Avg Token Savings", sav)
        summary.add_row("Scorecard HTML", str(out))
        console.print(summary)
