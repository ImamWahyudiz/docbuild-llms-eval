import json
from pathlib import Path

from click.testing import CliRunner

from docbuild_llms_eval.cli import main
from docbuild_llms_eval.evaluator import audit_directory

FIXTURES = Path(__file__).parent / "fixtures"


def test_docbook_fixture_content_passes() -> None:
    """Test that the docbook fixture audit passes successfully."""
    report = audit_directory(FIXTURES / "docbook", html_dir=FIXTURES / "docbook")
    assert report.passed is True
    assert report.error_count == 0
    assert report.warning_count == 0
    assert len(report.file_results) == 2
    assert all(
        fr.token_savings_pct is not None and fr.token_savings_pct > 0 for fr in report.file_results
    )


def test_antora_fixture_content_passes() -> None:
    """Test that the antora fixture audit passes successfully."""
    report = audit_directory(FIXTURES / "antora", html_dir=FIXTURES / "antora")
    assert report.passed is True
    assert report.error_count == 0
    assert report.warning_count == 0
    assert len(report.file_results) == 1


def test_broken_fixture_detects_silent_loss_and_leaks() -> None:
    """Test that the broken fixture correctly detects silent loss and content leaks."""
    report = audit_directory(FIXTURES / "broken", html_dir=FIXTURES / "broken")
    assert report.passed is False
    codes = {f.code for fr in report.file_results for f in fr.findings}
    expected_codes = {
        "MD_LEAKED_PLACEHOLDER",
        "MD_RAW_HTML_TABLE",
        "MD_FRONTMATTER_DELIVERABLE_ID",
        "MD_RAW_CATEGORY_ID",
        "MD_MALFORMED_ANCHOR",
        "MD_BROKEN_LIST_ITEM",
        "SILENT_LOSS_ADMONITION",
        "MD_EMPTY_BODY",
    }
    assert expected_codes.issubset(codes)


def test_cli_audit_pass_and_json_out(tmp_path: Path) -> None:
    """Test CLI audit command passing and generating JSON output."""
    runner = CliRunner()
    json_path = tmp_path / "out" / "report.json"
    result = runner.invoke(
        main,
        [
            "audit",
            str(FIXTURES / "docbook"),
            "--html-dir",
            str(FIXTURES / "docbook"),
            "--json-out",
            str(json_path),
        ],
    )
    assert result.exit_code == 0
    assert json_path.exists()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["index_result"]["exists"] is True
    assert len(data["file_results"]) == 2


def test_cli_audit_fail_on_broken() -> None:
    """Test CLI audit command failing on the broken fixture."""
    runner = CliRunner()
    result = runner.invoke(
        main, ["audit", str(FIXTURES / "broken"), "--html-dir", str(FIXTURES / "broken")]
    )
    assert result.exit_code == 1


def test_cli_audit_strict_fails_on_warnings(tmp_path: Path) -> None:
    """Test that strict mode causes warnings to fail the CLI audit."""
    md = tmp_path / "page.md"
    md.write_text("# No Frontmatter\n\nSome content here for testing.\n", encoding="utf-8")
    llms = tmp_path / "llms.txt"
    llms.write_text("# Doc\n\n> Summary\n\n## Files\n\n- [Page](page.md)\n", encoding="utf-8")

    runner = CliRunner()
    res_normal = runner.invoke(main, ["audit", str(tmp_path)])
    assert res_normal.exit_code == 0

    res_strict = runner.invoke(main, ["audit", str(tmp_path), "--strict"])
    assert res_strict.exit_code == 1
