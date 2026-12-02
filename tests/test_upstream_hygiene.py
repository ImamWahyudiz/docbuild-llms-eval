"""Tests for upstream dependency hygiene in evaluator modules."""

import ast
from pathlib import Path


def test_upstream_hygiene() -> None:
    """Scan evaluator source files for forbidden upstream dependencies."""
    evaluator_dir = Path("src/docbuild_llms_eval/evaluator")
    forbidden = {"fastmcp", "mcp", "jinja2", "openai", "anthropic", "google"}

    for py_file in evaluator_dir.glob("**/*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_name = alias.name.split(".")[0]
                    assert root_name not in forbidden, (
                        f"Forbidden import '{alias.name}' in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_name = node.module.split(".")[0]
                    assert root_name not in forbidden, (
                        f"Forbidden import from '{node.module}' in {py_file}"
                    )
