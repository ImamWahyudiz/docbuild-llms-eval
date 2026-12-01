"""Single-file HTML AI-Readiness Scorecard renderer."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuild_llms_eval.benchmark.tasks import BenchmarkReport

_TEMPLATES_DIR = Path(__file__).parent / "templates"


def render_scorecard(report: BenchmarkReport, output_path: Path | None = None) -> str:
    """Render a self-contained single-file HTML AI-Readiness Scorecard."""
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
    )
    template = env.get_template("scorecard.html.j2")

    all_findings = []
    if report.audit_report.index_result is not None:
        all_findings.extend(report.audit_report.index_result.findings)
    for fr in report.audit_report.file_results:
        all_findings.extend(fr.findings)

    html = template.render(report=report, all_findings=all_findings)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8")
    return html
