# Hack Week 26 Execution Plan (Accelerated 2+2 Schedule)

**Dates:** Monday, Nov 30 – Thursday, Dec 3, 2026 (Friday, Dec 4: Demo & Buffer)
**Goal:** Ship a working 3-layer **AI-Readiness Eval & MCP Testbed for `docbuild`** in Days 1–2, then dedicate Days 3–4 to bug fixing, real-data stress testing, documentation, evaluation reporting, and Hack Week 26 presentation/close prep.

---

## Day 1 (Mon, Nov 30) — Setup, Real Data, PR Research & Layer 1 Index Audit *(Completed)*
- **Completed:**
  - Posted Hack Week 26 project page and coordinated with `@tomschr` on `openSUSE/docbuild#800`.
  - Set up `uv` workspace and built real SLES 16.1 HTML + Markdown + `llms.txt` deliverables (`DC-SLE-os-identification`, `DC-SLES-ansible-roles`) via `docbuild` Quickstart (and identified the `en/DC-*` `<subdir>en</subdir>` Quickstart config mismatch).
  - Researched active `docbuild` PRs (`#831`, `#833`, `#818`) and epic `#800` sub-issues (`#804`, `#805`, `#828`) in [docs/DOCBUILD_PR_RESEARCH.md](DOCBUILD_PR_RESEARCH.md).
  - Created offline fixtures (`tests/fixtures/{docbook,antora,broken}/`), Layer 1 Pydantic models (`evaluator/models.py`), `llms.txt` index auditor (`evaluator/index_audit.py`), `content_audit.py`, and `docbuild-eval audit` CLI.

## Day 2 (Tue, Dec 1) — Layer 2 Mini MCP Server & Layer 3 Benchmark + HTML Scorecard *(Completed)*
- **Layer 2 (`mcp_server/`):**
  - Implemented `list_deliverables`, `get_llms_index`, `read_doc_markdown` (with `Path.resolve()` root-containment check), and `search_docs` in `src/docbuild_llms_eval/mcp_server/server.py`.
  - Wired `docbuild-eval mcp --root <dir>` and `docbuild-llms-mcp` with `tests/test_mcp_server.py` (including path-traversal and symlink-escape tests).
- **Layer 3 (`benchmark/`):**
  - Implemented `src/docbuild_llms_eval/benchmark/tasks.py`, `runner.py` (deterministic offline navigation evaluator with Hop 1 `llms.txt` + Hop 2 MCP search fallback), and `scorecard.py` + Jinja2 HTML scorecard template.
  - Wired `docbuild-eval bench` in `cli.py` and added unit tests.

## Day 3 (Wed, Dec 2) — Bug Fixing, Real-Data Stress Testing & Upstream Readiness *(Completed)*
- **Stress Testing & Bug Fixes:**
  - Ran `docbuild-eval audit`, `docbuild-llms-mcp`, and `docbuild-eval bench` end-to-end against the real 4-deliverable SLES 16.1 build (`~/Documents/docbuild/target`), fixed discovered edge cases, added multi-format exports (`json`, `markdown`, `sarif`, `junit`, `csv`), PR `#842` main-page TOC checks, and inflection/IDF Hop 1 scoring.
  - Filed upstream issues [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856) and [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857).
- **Upstream Readiness:**
  - Verified zero MCP/LLM imports in `evaluator/` via `tests/test_upstream_hygiene.py`.
  - Verified full `uv run pytest` (42 passed), `uv run ruff check`, and `uv run ruff format --check` pass cleanly.

## Day 4 (Thu, Dec 3) — Documentation, Evaluation Report & Hack Week Close Prep *(Completed)*
- **Documentation:**
  - Updated `README.md` with multi-format CLI/MCP usage, sample `audit` output, HTML scorecard breakdown, and SLES 16.1 highlights.
- **Evaluation Report & Upstream Sharing:**
  - Wrote [docs/SLES16_EVAL_REPORT.md](SLES16_EVAL_REPORT.md) summarizing the 4-deliverable SLES 16.1 findings and filed upstream issues (`#856`, `#857`).
- **Presentation & Hack Week Close Report:**
  - Prepared the 2-minute demo walkthrough script and 5-slide outline in [docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md) and the Hack Week 26 close report + `#800` comment in [docs/HACKWEEK_CLOSE_REPORT.md](HACKWEEK_CLOSE_REPORT.md).

## Day 5 (Fri, Dec 4) — Buffer & Final Hack Week Demo / Submission
- Finalize demo recording, post final results on the Hack Week 26 project page, and share Layer 1 findings on `openSUSE/docbuild#800`.

---

## Scope-Cut Fallback Rules
- If Layer 2 + Layer 3 run tight on Day 2, keep Layer 3 benchmark in **offline deterministic mode only** (skip live-LLM API integration) so the HTML scorecard and MCP server still ship cleanly before Day 3 testing.

---

## Contributor Quickstart & GitHub Issue Map

New to this Hack Week 26 project? Start here:

### 1. Local Setup (3 Commands)
```bash
uv sync --extra mcp          # Install core, dev (pytest/ruff), and FastMCP extras
uv run pytest                # Run offline unit tests
uv run ruff check && uv run ruff format --check
```

### 2. Critical Architecture Rule
- **`src/docbuild_llms_eval/evaluator/` (Layer 1)** must stay **100% deterministic, offline, and free of `fastmcp`, `mcp`, or LLM SDK imports** so it can be upstreamed cleanly to [`openSUSE/docbuild#800`](https://github.com/openSUSE/docbuild/issues/800).
- See [AGENTS.md](../AGENTS.md) for conventions, [PRD.md](PRD.md) for full requirements, and [DOCBUILD_PR_RESEARCH.md](DOCBUILD_PR_RESEARCH.md) for alignment with active `docbuild` PRs (`#831`, `#833`, `#818`).

### 3. Open GitHub Milestones & Issues
- **[Milestone 1: Day 1–2 Core Development](https://github.com/ImamWahyudiz/docbuild-llms-eval/milestone/1)**
  - `#1` (Closed) — Layer 1 Fixtures, Models & Index Audit
  - `#2` (Closed) — Layer 1 Silent-Loss & Content Audit + `audit` CLI
  - `#3` (Closed) — Layer 2 Read-Only `FastMCP` Server + `mcp` CLI
  - `#4` — Layer 3 Navigation Benchmark & HTML Scorecard *(implemented, pending final review)*
- **[Milestone 2: Day 3 Bug Fixing, Testing & Upstream Readiness](https://github.com/ImamWahyudiz/docbuild-llms-eval/milestone/2)**
  - `#5` — End-to-End Real-Data Stress Test (SLES 16.1) Tracker
  - `#6` — Layer 1 Upstream Readiness Audit for `openSUSE/docbuild#800`
  - `#8` (`bug`, `help wanted`) — PR `#833` non-mirrored HTML→MD pairing, route prefixes & root containment
  - `#9` (`bug`, `help wanted`) — Blockquote code-block regex, GFM table regex & Antora/DAPS DOM scoping
  - `#10` (`bug`, `good first issue`) — MCP `#fragment` stripping, leading-`/` path safety & `search_docs`
  - `#11` (`bug`, `help wanted`) — Benchmark Hop 1 `docs/` relative paths, suffix matching & scoring
  - `#12` (`enhancement`, `help wanted`) — Close Layer 1 PRD & PR `#831`/`#804` spec gaps
  - `#13` (`enhancement`, `good first issue`) — Upgrade DocBook/Antora fixtures & add missing unit tests
- **[Milestone 3: Day 4 Documentation, Report & Hack Week Close](https://github.com/ImamWahyudiz/docbuild-llms-eval/milestone/3)**
  - `#7` — Polish Documentation, Evaluation Report & Hack Week 26 Demo/Close Report
