# 5-Day Hack Week 26 Execution Plan

**Dates:** Monday, Nov 30 – Friday, Dec 4, 2026
**Goal:** Ship a working 3-layer **AI-Readiness Eval & MCP Testbed for `docbuild`** with a clean, upstreamable Layer 1 and a Friday demo scorecard.

---

## Day 1 (Mon, Nov 30) — Fixtures & Layer 1 Core Models + Index Audit
- **Community action:** Post Hack Week 26 project page and leave a short comment on `docbuild` epic `#800` tagging `@tomschr` and `@sushant-suse` requesting a small sample HTML tree (while building local fixtures in parallel so we are never blocked).
- **Build:**
  - `tests/fixtures/docbook/` and `tests/fixtures/antora/`: realistic HTML + generated `.md` + `llms.txt` pairs (including code blocks, `WARNING`/`NOTE` admonitions, tables, JSON-LD, and `<link rel="alternate">` tags) plus `tests/fixtures/broken/` edge cases.
  - `src/docbuild_llms_eval/evaluator/models.py`: Pydantic models (`AuditFinding`, `FileAuditResult`, `AuditReport`, severity levels).
  - `src/docbuild_llms_eval/evaluator/index_audit.py`: parse `llms.txt`, detect duplicate entries, check broken local links, and compute HTML-to-MD coverage.
- **Verify:** `uv run pytest` passes index audit tests on valid and broken fixtures.

## Day 2 (Tue, Dec 1) — Silent-Loss Detector, Token Metrics & `audit` CLI
- **Build:**
  - `src/docbuild_llms_eval/evaluator/content_audit.py`:
    - `justhtml` DOM inspection vs. Markdown analysis for code blocks, admonitions (`[!WARNING]`, `[!CAUTION]`, `[!IMPORTANT]`, `[!NOTE]`, `[!TIP]`), tables, and heading hierarchy.
    - Detect leaked `DOCBUILDMDIMG\d+END` / `DOCBUILDMDTBL\d+END` tokens and missing YAML frontmatter.
    - Compute HTML vs. Markdown token savings and boilerplate noise ratio.
  - Wire `docbuild-eval audit <target_dir> [--html-dir ...] [--json-out ...] [--strict]` in `cli.py` with `rich` terminal output.
- **Verify:** `uv run docbuild-eval audit tests/fixtures/docbook` and `tests/fixtures/broken` produce expected pass/fail exit codes and JSON output; `uv run ruff check` clean.

## Day 3 (Wed, Dec 2) — Layer 2 Mini MCP Server (`docbuild-llms-mcp`)
- **Build:**
  - Implement tools in `src/docbuild_llms_eval/mcp_server/server.py`:
    - `list_deliverables`
    - `get_llms_index`
    - `read_doc_markdown` (with `Path.resolve()` containment check)
    - `search_docs`
  - Wire `docbuild-eval mcp --root <dir>` in `cli.py`.
  - Add `tests/test_mcp_server.py` testing tool behavior and path-traversal rejection.
- **Verify:** `uv run pytest` passes MCP server tests; test connecting `docbuild-llms-mcp` over stdio from an MCP client.

## Day 4 (Thu, Dec 3) — Layer 3 Navigation Benchmark & HTML Scorecard
- **Build:**
  - `src/docbuild_llms_eval/benchmark/tasks.py`: YAML/JSON Q&A benchmark schema (`question`, `expected_doc`, `required_facts`) + sample 10–15 question suite for our fixtures (or maintainer-provided deliverable).
  - `src/docbuild_llms_eval/benchmark/runner.py`: deterministic offline navigation evaluator (scores `llms.txt` description matchability and hop count) + optional live-LLM mode.
  - `src/docbuild_llms_eval/benchmark/scorecard.py` + Jinja2 template: single-file HTML AI-Readiness Scorecard (A–F grade, token savings, silent-loss alerts, navigation accuracy).
  - Wire `docbuild-eval bench` in `cli.py`.
- **Verify:** `uv run docbuild-eval bench` generates `reports/scorecard.html` and passes unit tests.

## Day 5 (Fri, Dec 4) — Polish, Upstream Readiness & Hack Week Demo
- **Build & Polish:**
  - Run `docbuild-upstream-reviewer` checks on `evaluator/` to confirm zero MCP/LLM imports and clean `docbuild` compatibility.
  - Update `README.md` with real CLI output examples and screenshots/snippets of the HTML scorecard.
  - Record a 1–2 minute demo walkthrough and post final results on the Hack Week 26 project page (and share Layer 1 findings on `docbuild` epic `#800`).
- **Verify:** Full `uv run pytest` and `uv run ruff check` + `uv run ruff format --check` pass.

---

## Scope-Cut Fallback Rules
- If Layer 1 takes longer than Day 2, keep Layer 3 benchmark in **offline deterministic mode only** (skip live-LLM API integration) so the HTML scorecard and MCP server still ship cleanly by Friday.
- If no maintainer sample arrives by Day 2, benchmark against a small locally generated DocBook/Antora fixture tree derived from `docbuild` test patterns.
