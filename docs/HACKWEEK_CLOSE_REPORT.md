# Hack Week 26 Close Report & Upstream `#800` Update

---

## 1. Hack Week 26 Project Page Close Report

*(Copy-paste ready for the Hack Week 26 project page.)*

### Project Goal
Build an **AI-Readiness Evaluator & MCP Testbed (`docbuild-llms-eval`)** for [`openSUSE/docbuild`](https://github.com/openSUSE/docbuild) (`#800`) to verify that generated `llms.txt` indexes and Markdown deliverables are free of silent information loss, token-efficient, and navigable by real AI agents.

### What We Built
1. **Layer 1 — Upstreamable Evaluator (`src/docbuild_llms_eval/evaluator/`):**
   - 100% deterministic, offline, zero `fastmcp`/`mcp`/LLM SDK dependencies (enforced by `tests/test_upstream_hygiene.py`).
   - Audits `llms.txt` structure, duplicate URLs/headers, link integrity (`.md#fragment`, `<link rel="alternate">`, `<link rel="index">`), HTML→MD silent loss (code blocks, admonitions, GFM tables, heading hierarchy, PR `#842` main-page TOC preservation), leaked placeholders (`DOCBUILDMDIMG`/`DOCBUILDMDTBL`), Issue `#828` Cloudnative patterns, Issue `#804`/`#805` JSON-LD & empty-body checks, and deterministic token savings.
   - Multi-format CI outputs: `terminal` (Rich), `json`, `markdown`, `sarif` (2.1.0), `junit` XML, and `csv`.
2. **Layer 2 — Read-Only Mini MCP Server (`src/docbuild_llms_eval/mcp_server/`):**
   - `FastMCP` server (`docbuild-llms-mcp` / `docbuild-eval mcp`) exposing `list_deliverables`, `get_llms_index`, `read_doc_markdown`, and `search_docs` with strict `Path.resolve()` root-containment checks.
3. **Layer 3 — Agentic Navigation Benchmark & HTML Scorecard (`src/docbuild_llms_eval/benchmark/`):**
   - Evaluates ≤ 2-hop agent navigation (inflection-normalized, IDF-weighted Hop 1 matching + Hop 2 MCP search fallback) and generates a single-file HTML AI-Readiness Scorecard.
4. **Verification Suite:**
   - `42` offline `pytest` unit/regression tests passing across DocBook, Antora, and broken fixtures, plus clean `ruff check` and `ruff format --check`.

### Real-World SLES 16.1 Evaluation Results
Evaluated a full 4-deliverable SLES 16.1 build (`DC-SLE-comparison`, `DC-SLE-os-identification`, `DC-SLES-klp`, `DC-SLES-ansible-roles`) from `openSUSE/docbuild` `0.32.0` (`main` @ `52df7b727`):

| Metric | Measured Result |
| :--- | :--- |
| **HTML → MD Coverage** | `100.0%` (`12` unique `.md` files) |
| **Token Savings** | `64.1%`–`92.0%` (`81.9%` avg across 8 non-license files; `68.4%` avg all 12 files) |
| **Content Silent-Loss Errors** | `0` (code blocks, tables, admonitions, headings) |
| **Main-Page TOC Preservation (PR `#842`)** | `0` `SILENT_LOSS_MAIN_TOC` findings |
| **Category Name Resolution (PR `#855`)** | `0` `MD_RAW_CATEGORY_ID` findings (`0` findings on all 12 `.md` files) |
| **`<link rel="alternate">` / `<link rel="index">`** | `0` missing tags |
| **Audit Findings** | `75` errors \| `30` warnings \| `58` info |
| **Navigation Accuracy** | `100.0%` (`3/3` tasks) at `1.00` avg hops |
| **Composite AI-Readiness Score** | `50.0 / 100` (**Grade F** — `#856` duplicate URL errors clamp `audit_score` to `0.0`) |

### Upstream `openSUSE/docbuild` Impact
- **Filed [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856):** Multi-deliverable `docbuild build run` rescans the shared `html/` tree per deliverable, appending duplicate `llms.txt` entries (`87` entries for `12` unique URLs) and `8` H1 headers.
- **Filed [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857):** `rh-*.html` pages produce malformed `[| <Product>]` titles in `llms.txt`, and `rh-*.md` / `doc-gfdl-license.md` are indexed by default (~20.4k tokens across 4 license files).
- **Verified Upstream Fixes:** PR `#842` (main-page TOC preservation), PR `#851` (SLES 16.1 Quickstart `DC-*` deliverable config), and PR `#855` (resolved `MD_RAW_CATEGORY_ID` from `12` → `0`).

### Next Steps
- Upstream `src/docbuild_llms_eval/evaluator/` (Layer 1) into `openSUSE/docbuild/tools/` under epic `#800` as a CI/build quality gate.
- Re-run `docbuild-eval` against SLES 16.1 once `#856` and `#857` are resolved to confirm the composite score moves from **F** to **A/B**.

---

## 2. Ready-to-Post Comment for `openSUSE/docbuild#800`

*(Copy-paste ready for `@tomschr` and the `docbuild` team on [`openSUSE/docbuild#800`](https://github.com/openSUSE/docbuild/issues/800).)*

> Hi `@tomschr` and team — wrapping up Hack Week 26 on [`docbuild-llms-eval`](https://github.com/ImamWahyudiz/docbuild-llms-eval), we ran an end-to-end evaluation against a full 4-deliverable SLES 16.1 build (`DC-SLE-comparison`, `DC-SLE-os-identification`, `DC-SLES-klp`, `DC-SLES-ansible-roles`) on `openSUSE/docbuild` `0.32.0` (`52df7b727`).
>
> **Summary of Findings** (full report: [`docs/SLES16_EVAL_REPORT.md`](https://github.com/ImamWahyudiz/docbuild-llms-eval/blob/main/docs/SLES16_EVAL_REPORT.md)):
> - **Per-page HTML → MD conversion is very solid:** `100.0%` coverage across `12` unique `.md` files, `64.1%`–`92.0%` token savings (`81.9%` avg across the 8 non-license files; `68.4%` avg all 12 files), `0` silent-loss errors, `0` missing `<link rel="alternate">` / `<link rel="index">` tags, `0` `SILENT_LOSS_MAIN_TOC` findings (PR `#842`), and `0` `MD_RAW_CATEGORY_ID` findings (PR `#855` fixed raw `cat.*` IDs, leaving `0` findings on all 12 `.md` files).
> - **Agentic navigation:** `100.0%` (`3/3` tasks) at `1.00` avg hops in our Layer 3 benchmark.
> - **Remaining `llms.txt` & auxiliary page bugs:**
>   - `#856` — `build run` rescans the shared `html/` tree per deliverable, producing `87` `llms.txt` entries (`75` duplicate URL errors) and `8` H1 headers.
>   - `#857` — `rh-*.html` pages render with `[| <Product>]` titles in `llms.txt`, and `rh-*.md` / `doc-gfdl-license.md` are indexed by default.
>
> **Upstream Readiness:**
> Our Layer 1 evaluator (`src/docbuild_llms_eval/evaluator/`) is 100% deterministic, offline, and has **zero** `fastmcp`/`mcp`/LLM SDK dependencies (only `justhtml`, `pydantic`, `pyyaml`, `rich`, `click`), with `sarif`, `junit`, `json`, `markdown`, and `csv` outputs. If it's useful to the team, I'd be happy to open a follow-up PR to upstream Layer 1 into `docbuild/tools/` as an optional quality gate for `#800`.
