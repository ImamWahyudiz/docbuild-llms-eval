import json
from pathlib import Path

from click.testing import CliRunner

from docbuild_llms_eval.benchmark import (
    load_benchmark_suite,
    render_scorecard,
    run_benchmark,
)
from docbuild_llms_eval.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_run_benchmark_docbook_fixture() -> None:
    suite = load_benchmark_suite(FIXTURES / "docbook" / "benchmark_tasks.yaml")
    report = run_benchmark(FIXTURES / "docbook", suite, html_dir=FIXTURES / "docbook")
    assert report.navigation_accuracy_pct == 100.0
    assert report.avg_hops <= 2.0
    assert report.grade in {"A", "B"}
    assert all(t.passed for t in report.task_results)


def test_render_scorecard_outputs_self_contained_html(tmp_path: Path) -> None:
    suite = load_benchmark_suite(FIXTURES / "docbook" / "benchmark_tasks.yaml")
    report = run_benchmark(FIXTURES / "docbook", suite, html_dir=FIXTURES / "docbook")
    out_html = tmp_path / "scorecard.html"
    html = render_scorecard(report, output_path=out_html)
    assert out_html.exists()
    assert suite.name in html
    assert "db-snapshots" in html and "db-rollback" in html


def test_cli_bench_generates_scorecard_and_json(tmp_path: Path) -> None:
    out_html = tmp_path / "reports" / "scorecard.html"
    out_json = tmp_path / "reports" / "report.json"
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "bench",
            str(FIXTURES / "docbook"),
            "--tasks",
            str(FIXTURES / "docbook" / "benchmark_tasks.yaml"),
            "--html-dir",
            str(FIXTURES / "docbook"),
            "--out",
            str(out_html),
            "--json-out",
            str(out_json),
        ],
    )
    assert result.exit_code == 0
    assert out_html.exists() and out_json.exists()
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["grade"] in {"A", "B"}
