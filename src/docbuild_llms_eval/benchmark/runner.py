"""Deterministic offline agentic navigation benchmark runner."""

from __future__ import annotations

import math
import re
from pathlib import Path
from urllib.parse import urlsplit

from docbuild_llms_eval.benchmark.tasks import (
    BenchmarkReport,
    BenchmarkSuite,
    BenchmarkTask,
    TaskResult,
)
from docbuild_llms_eval.evaluator import audit_directory, parse_llms_txt
from docbuild_llms_eval.mcp_server import DocsStore

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "s",
        "the",
        "to",
        "what",
        "where",
        "which",
        "with",
    }
)
_WORD_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*")


def _normalize_token(tok: str) -> str:
    """Apply lightweight English inflection normalization for offline matching."""
    if len(tok) <= 3:
        return tok
    if tok.endswith("ies") and len(tok) > 4:
        return tok[:-3] + "y"
    if tok.endswith("ing") and len(tok) > 5:
        return tok[:-3]
    if tok.endswith("ed") and len(tok) > 4:
        return tok[:-2]
    if tok.endswith(("sses", "shes", "ches", "xes", "zes")) and len(tok) > 4:
        return tok[:-2]
    if tok.endswith("s") and not tok.endswith(("ss", "us", "is")) and len(tok) > 3:
        return tok[:-1]
    return tok


def _raw_tokens(text: str) -> set[str]:
    """Extract un-normalized lowercase non-stopword tokens for literal substring search."""
    return {tok for tok in _WORD_RE.findall(text.lower()) if tok not in _STOPWORDS}


def _tokenize(text: str) -> set[str]:
    """Extract normalized lowercase non-stopword tokens (splitting compound identifiers too)."""
    raw_tokens = _WORD_RE.findall(text.lower())
    tokens: set[str] = set()
    for tok in raw_tokens:
        if tok not in _STOPWORDS:
            norm = _normalize_token(tok)
            if norm not in _STOPWORDS:
                tokens.add(norm)
        for sub in re.split(r"[-_./]", tok):
            if len(sub) > 1 and sub not in _STOPWORDS:
                norm_sub = _normalize_token(sub)
                if norm_sub not in _STOPWORDS:
                    tokens.add(norm_sub)
    return tokens


def _normalize_doc_ref(ref: str) -> str:
    """Normalize a Markdown path or URL for suffix matching (ignoring #fragment)."""
    path_only = urlsplit(ref.strip()).path.lstrip("/")
    return Path(path_only).as_posix().lower()


def _matches_expected(candidate: str, expected: str) -> bool:
    """Return True if `candidate` matches `expected` by exact or suffix path."""
    cand = _normalize_doc_ref(candidate)
    exp = _normalize_doc_ref(expected)
    if not cand or not exp:
        return False
    return cand == exp or cand.endswith(f"/{exp}")


def _resolve_llms_entry_for_store(entry_url: str, deliverable: str, store: DocsStore) -> str:
    """Resolve an `llms.txt` entry URL relative to the `llms.txt` directory for `DocsStore`."""
    raw_path = urlsplit(entry_url.strip()).path
    if raw_path.startswith("/"):
        return raw_path
    if deliverable in {".", ""}:
        if not (store.root / "llms.txt").is_file() and (store.root / "docs" / "llms.txt").is_file():
            return f"docs/{raw_path}"
        return raw_path
    prefix = deliverable.strip("/")
    if raw_path.startswith(f"{prefix}/"):
        return raw_path
    return f"{prefix}/{raw_path}"


def compute_grade(score: float) -> str:
    """Map a 0–100 composite score to an A–F letter grade."""
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 60.0:
        return "D"
    return "F"


def evaluate_task(task: BenchmarkTask, store: DocsStore) -> TaskResult:
    """Evaluate whether an agent locates `task.expected_doc` in <= 2 hops."""
    q_tokens = _tokenize(task.question)
    deliverable = task.deliverable or "."

    # Hop 1: Score llms.txt index entries by token overlap with the question
    selected_doc: str | None = None
    hops = 3
    try:
        index_text = store.get_llms_index(deliverable)
        _, _, _, entries = parse_llms_txt(index_text)
    except (FileNotFoundError, ValueError):
        entries = []

    # Compute IDF weights across deduplicated llms.txt entries so generic product
    # terms (e.g. "suse", "linux") do not outweigh specific topic terms.
    entry_token_pairs: list[tuple[str, set[str]]] = []
    unique_doc_tokens: dict[str, set[str]] = {}
    for entry in entries:
        entry_text = f"{entry.title} {entry.description or ''} {entry.url}"
        toks = _tokenize(entry_text)
        entry_token_pairs.append((entry.url, toks))
        doc_key = _normalize_doc_ref(entry.url)
        unique_doc_tokens.setdefault(doc_key, set()).update(toks)

    n_docs = len(unique_doc_tokens)
    df: dict[str, int] = {}
    for doc_toks in unique_doc_tokens.values():
        for tok in doc_toks:
            df[tok] = df.get(tok, 0) + 1

    best_entry_url: str | None = None
    best_entry_score = 0.0
    for entry_url, entry_toks in entry_token_pairs:
        overlap = q_tokens & entry_toks
        score = sum(math.log((n_docs + 1) / (df.get(t, 0) + 1)) + 1.0 for t in overlap)
        if score > best_entry_score:
            best_entry_score = score
            best_entry_url = entry_url

    if best_entry_url is not None and _matches_expected(best_entry_url, task.expected_doc):
        selected_doc = _resolve_llms_entry_for_store(best_entry_url, deliverable, store)
        hops = 1
    else:
        # Hop 2: Fall back to MCP keyword search across Markdown files
        raw_q_tokens = _raw_tokens(task.question)
        query = " ".join(sorted(raw_q_tokens | q_tokens)) or task.question
        hits = store.search_docs(query, deliverable=task.deliverable, max_results=5)
        if hits:
            selected_doc = hits[0]["path"]
            if _matches_expected(selected_doc, task.expected_doc):
                hops = 2
        elif best_entry_url is not None:
            selected_doc = _resolve_llms_entry_for_store(best_entry_url, deliverable, store)

    located_within_2_hops = hops <= 2 and selected_doc is not None
    facts_found: list[str] = []
    facts_missing: list[str] = list(task.required_facts)

    if located_within_2_hops and selected_doc is not None:
        try:
            content = store.read_doc_markdown(selected_doc)
            lower_content = content.lower()
            facts_found = [f for f in task.required_facts if f.lower() in lower_content]
            facts_missing = [f for f in task.required_facts if f.lower() not in lower_content]
        except (FileNotFoundError, ValueError):
            located_within_2_hops = False

    passed = located_within_2_hops and len(facts_missing) == 0
    return TaskResult(
        task_id=task.id,
        question=task.question,
        expected_doc=task.expected_doc,
        selected_doc=selected_doc,
        hops=hops,
        located_within_2_hops=located_within_2_hops,
        facts_found=facts_found,
        facts_missing=facts_missing,
        passed=passed,
    )


def run_benchmark(
    target_dir: Path,
    suite: BenchmarkSuite,
    html_dir: Path | None = None,
) -> BenchmarkReport:
    """Run Layer 1 audit + Layer 3 navigation benchmark and compute AI-Readiness grade."""
    resolved_target = target_dir.resolve()
    audit_report = audit_directory(resolved_target, html_dir=html_dir)
    store = DocsStore(resolved_target)

    task_results = [evaluate_task(task, store) for task in suite.tasks]
    if task_results:
        passed_count = sum(1 for r in task_results if r.passed)
        nav_accuracy = round((passed_count / len(task_results)) * 100.0, 2)
        avg_hops = round(sum(r.hops for r in task_results) / len(task_results), 2)
    else:
        nav_accuracy = 0.0
        avg_hops = 0.0

    savings_vals = [
        fr.token_savings_pct for fr in audit_report.file_results if fr.token_savings_pct is not None
    ]
    avg_savings = round(sum(savings_vals) / len(savings_vals), 2) if savings_vals else None

    audit_score = max(
        0.0,
        100.0 - (15.0 * audit_report.error_count) - (3.0 * audit_report.warning_count),
    )
    if audit_report.index_result is not None:
        if not audit_report.index_result.exists:
            audit_score = min(audit_score, 40.0)
        cov = audit_report.index_result.html_to_md_coverage
        if cov is not None and cov < 100.0:
            audit_score = max(0.0, audit_score - 0.3 * (100.0 - cov))

    composite_score = round((0.5 * audit_score) + (0.5 * nav_accuracy), 2)
    grade = compute_grade(composite_score)

    return BenchmarkReport(
        suite_name=suite.name,
        target_dir=str(resolved_target),
        grade=grade,
        score=composite_score,
        navigation_accuracy_pct=nav_accuracy,
        avg_hops=avg_hops,
        avg_token_savings_pct=avg_savings,
        audit_report=audit_report,
        task_results=task_results,
    )
