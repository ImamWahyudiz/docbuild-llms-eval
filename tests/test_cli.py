"""Smoke tests for the docbuild-eval CLI."""

from click.testing import CliRunner

from docbuild_llms_eval import __version__
from docbuild_llms_eval.cli import main


def test_cli_help() -> None:
    """Verify root CLI help lists all planned subcommands."""
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "audit" in result.output
    assert "mcp" in result.output
    assert "bench" in result.output


def test_cli_version() -> None:
    """Verify --version reports package version."""
    runner = CliRunner()
    result = runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_audit_help() -> None:
    """Verify audit subcommand help renders cleanly."""
    runner = CliRunner()
    result = runner.invoke(main, ["audit", "--help"])
    assert result.exit_code == 0
    assert "Layer 1" in result.output
