"""Layer 3 agentic navigation benchmark and HTML scorecard."""

from docbuild_llms_eval.benchmark.runner import compute_grade, evaluate_task, run_benchmark
from docbuild_llms_eval.benchmark.scorecard import render_scorecard
from docbuild_llms_eval.benchmark.tasks import (
    BenchmarkReport,
    BenchmarkSuite,
    BenchmarkTask,
    TaskResult,
    load_benchmark_suite,
)

__all__ = [
    "BenchmarkReport",
    "BenchmarkSuite",
    "BenchmarkTask",
    "TaskResult",
    "compute_grade",
    "evaluate_task",
    "load_benchmark_suite",
    "render_scorecard",
    "run_benchmark",
]
