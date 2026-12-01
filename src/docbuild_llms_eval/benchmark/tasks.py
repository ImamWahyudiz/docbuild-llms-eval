"""Pydantic schemas and loaders for Layer 3 navigation benchmark tasks."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from docbuild_llms_eval.evaluator.models import AuditReport


class BenchmarkTask(BaseModel):
    """Single ground-truth navigation and fact-retrieval task."""

    id: str
    question: str
    expected_doc: str
    required_facts: list[str] = Field(default_factory=list)
    deliverable: str | None = None


class BenchmarkSuite(BaseModel):
    """Collection of benchmark tasks for a docbuild output tree."""

    name: str
    tasks: list[BenchmarkTask] = Field(default_factory=list)


class TaskResult(BaseModel):
    """Evaluation outcome for a single benchmark task."""

    task_id: str
    question: str
    expected_doc: str
    selected_doc: str | None = None
    hops: int
    located_within_2_hops: bool
    facts_found: list[str] = Field(default_factory=list)
    facts_missing: list[str] = Field(default_factory=list)
    passed: bool


class BenchmarkReport(BaseModel):
    """Combined Layer 1 audit + Layer 3 navigation benchmark scorecard report."""

    suite_name: str
    target_dir: str
    grade: str
    score: float
    navigation_accuracy_pct: float
    avg_hops: float
    avg_token_savings_pct: float | None = None
    audit_report: AuditReport
    task_results: list[TaskResult] = Field(default_factory=list)


def load_benchmark_suite(path: Path) -> BenchmarkSuite:
    """Load a benchmark suite from a YAML or JSON file."""
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
    else:
        data = yaml.safe_load(raw)
    return BenchmarkSuite.model_validate(data)
