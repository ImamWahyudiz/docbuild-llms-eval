import json
from pathlib import Path

from click.testing import CliRunner

from docbuild_llms_eval.benchmark import (
    BenchmarkSuite,
    BenchmarkTask,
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


def test_hop1_stemming_and_idf_tiebreak(tmp_path: Path) -> None:
    """Verify inflection normalization + IDF weighting routes SLES OS ID in 1 hop."""
    (tmp_path / "SLES-ansible-roles").mkdir()
    (tmp_path / "SLE-os-identification").mkdir()
    (tmp_path / "SLES-ansible-roles" / "index.md").write_text(
        "---\ntitle: Ansible\n---\n\n# Ansible\n\nSystem roles.\n",
        encoding="utf-8",
    )
    (tmp_path / "SLE-os-identification" / "index.md").write_text(
        "---\ntitle: OS ID\n---\n\n# OS ID\n\nIdentify SUSE Linux.\n",
        encoding="utf-8",
    )
    (tmp_path / "llms.txt").write_text(
        "# SLES\n\n> Docs\n\n## Files\n\n"
        "- [Ansible Linux System Roles | SUSE Linux Enterprise Server 16.1]"
        "(SLES-ansible-roles/index.md)\n"
        "- [Identifying Operating Systems in SUSE Linux | SUSE Linux]"
        "(SLE-os-identification/index.md)\n",
        encoding="utf-8",
    )

    suite = BenchmarkSuite(
        name="Stemming + IDF",
        tasks=[
            BenchmarkTask(
                id="sles-os-id",
                question="How do I identify the operating system in SUSE Linux?",
                expected_doc="SLE-os-identification/index.md",
                required_facts=["SUSE Linux"],
            )
        ],
    )
    report = run_benchmark(tmp_path, suite)
    assert report.task_results[0].passed is True
    assert report.task_results[0].hops == 1
    assert report.task_results[0].selected_doc == "SLE-os-identification/index.md"


def test_hop2_search_docs_preserves_raw_ies_tokens(tmp_path: Path) -> None:
    """Verify Hop 2 search_docs still matches un-normalized `-ies` words like `repositories`."""
    (tmp_path / "llms.txt").write_text(
        "# Docs\n\n> General overview\n\n## Files\n\n"
        "- [Overview](overview.md)\n"
        "- [Zypper](zypper.md)\n",
        encoding="utf-8",
    )
    (tmp_path / "overview.md").write_text("---\ntitle: Overview\n---\n\nGeneral info.\n")
    (tmp_path / "zypper.md").write_text(
        "---\ntitle: Zypper\n---\n\nConfigure software repositories with zypper.\n"
    )

    suite = BenchmarkSuite(
        name="Hop 2 -ies",
        tasks=[
            BenchmarkTask(
                id="t_repos",
                question="How do I configure software repositories?",
                expected_doc="zypper.md",
                required_facts=["software repositories"],
            )
        ],
    )
    report = run_benchmark(tmp_path, suite)
    assert report.task_results[0].passed is True
    assert report.task_results[0].hops == 2
