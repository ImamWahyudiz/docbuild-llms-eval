"""Command-line interface for docbuild-llms-eval."""

import click

from docbuild_llms_eval import __version__


@click.group()
@click.version_option(version=__version__, prog_name="docbuild-eval")
def main() -> None:
    """AI-Readiness Evaluator & MCP Testbed for docbuild llms.txt outputs."""


@main.command()
def audit() -> None:
    """Run Layer 1 structural, link, and silent-loss audit on docbuild output."""
    click.echo("audit command is not yet implemented (planned for Day 1-2).")


@main.command()
def mcp() -> None:
    """Start the Layer 2 docbuild-llms-mcp server."""
    click.echo("mcp command is not yet implemented (planned for Day 3).")


@main.command()
def bench() -> None:
    """Run Layer 3 agentic navigation benchmark and generate HTML scorecard."""
    click.echo("bench command is not yet implemented (planned for Day 4-5).")
