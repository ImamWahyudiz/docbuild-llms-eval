# Hack Week 26 Demo Walkthrough Script

**Project:** `docbuild-llms-eval` — AI-Readiness Eval & MCP Testbed for `openSUSE/docbuild`  
**Target Duration:** 2:00 minutes  
**Target Environment:** `openSUSE/docbuild` (`0.32.0`, `main` @ `52df7b727`) SLES 16.1 build (`sles/16.1/en-us`) or offline fixtures (`tests/fixtures/`)

---

## 2-Minute Demo Script (5 Beats)

### `0:00–0:20` — Problem Statement & 3-Layer Architecture
- **Show:** Repo layout (`src/docbuild_llms_eval/{evaluator,mcp_server,benchmark}`) or Slide 1–2.
- **Say:**
  > "`openSUSE/docbuild` generates Markdown and `llms.txt` indexes for SUSE and openSUSE documentation, but converting HTML to Markdown isn't enough—we need to know if the output is actually **AI-ready**: free of silent information loss, token-efficient, and navigable by agents.
  > `docbuild-llms-eval` solves this in 3 layers: **Layer 1 (`evaluator/`)** is 100% offline, deterministic, and upstreamable to `docbuild`; **Layer 2 (`mcp_server/`)** exposes the docs via a read-only `FastMCP` server; and **Layer 3 (`benchmark/`)** scores agentic navigation and renders a single-file HTML scorecard."

### `0:20–0:50` — Layer 1: `docbuild-eval audit`
- **Run:**
  ```bash
  uv run docbuild-eval audit ~/Documents/docbuild/target/docs \
    --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
    --exclude doc-gfdl-license.html
  ```
- **Show:** Terminal summary and multi-format export (`-f markdown`, `--export sarif=...`, `--export junit=...`).
- **Say:**
  > "Running Layer 1 against a real 4-deliverable SLES 16.1 build (`DC-SLE-comparison`, `DC-SLE-os-identification`, `DC-SLES-klp`, `DC-SLES-ansible-roles`) shows strong per-page conversion: **100.0% coverage** across 12 Markdown files, **64.1%–92.0% token savings**, **0 silent-loss errors**, **0 `SILENT_LOSS_MAIN_TOC` findings** (PR `#842`), and **0 per-file findings** after PR `#855` resolved category names.
  > At the same time, the audit immediately caught real upstream bugs: **75 duplicate URL errors** (`87` entries) and **8 H1 headers** in `llms.txt`, plus malformed `rh-*.md` titles—which we filed as `openSUSE/docbuild#856` and `#857`."

### `0:50–1:15` — Layer 2: `docbuild-llms-mcp`
- **Run / Show:**
  ```bash
  uv run docbuild-llms-mcp --root ~/Documents/docbuild/target/docs
  ```
- **Say:**
  > "Layer 2 wraps the generated `llms.txt` and `.md` deliverables in a read-only `FastMCP` server with four tools: `list_deliverables`, `get_llms_index`, `read_doc_markdown`, and `search_docs`.
  > Every file read enforces `Path.resolve()` root-directory containment so symlinks or path-traversal attempts cannot escape `--root`."

### `1:15–1:45` — Layer 3: `docbuild-eval bench` & HTML Scorecard
- **Run & Open:**
  ```bash
  uv run docbuild-eval bench ~/Documents/docbuild/target/docs \
    --tasks tests/fixtures/sles16_benchmark_tasks.yaml \
    --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
    --out reports/sles16_scorecard.html -f markdown
  ```
- **Show:** `reports/sles16_scorecard.html` in a browser.
- **Say:**
  > "Layer 3 tests whether an agent can locate the right documentation page in at most 2 hops. With inflection normalization and IDF-weighted Hop 1 matching, navigation accuracy is **100.0% (3/3 tasks)** at **1.00 average hops**.
  > On the HTML scorecard, the composite score is **50.0 / 100 (Grade F)**—not because the Markdown is bad, but because the `#856` duplicate URL errors clamp the audit score to `0.0`. Fixing `#856` immediately unlocks the real grade."

### `1:45–2:00` — Upstream Impact & Next Steps
- **Show:** `docs/SLES16_EVAL_REPORT.md` and `tests/test_upstream_hygiene.py`.
- **Say:**
  > "Every check in `evaluator/` has zero MCP or LLM SDK imports, verified by automated hygiene tests and 44 offline pytest cases. We've already filed `#856` and `#857` upstream and verified PRs `#842` and `#851`. Next step: upstream Layer 1 into `openSUSE/docbuild/tools/` under epic `#800` as a build/CI quality gate."

---

## Commands Cheat Sheet

### Real SLES 16.1 Target (`~/Documents/docbuild/target`)
```bash
# 1. Layer 1 audit (Rich terminal + multi-format CI exports)
uv run docbuild-eval audit ~/Documents/docbuild/target/docs \
  --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
  --exclude doc-gfdl-license.html \
  -f markdown -o /tmp/sles16_full_audit.md \
  --export sarif=/tmp/sles16_full_audit.sarif \
  --export junit=/tmp/sles16_full_audit.xml \
  --export csv=/tmp/sles16_full_audit.csv

# 2. Layer 2 read-only MCP server
uv run docbuild-llms-mcp --root ~/Documents/docbuild/target/docs

# 3. Layer 3 navigation benchmark + HTML scorecard
uv run docbuild-eval bench ~/Documents/docbuild/target/docs \
  --tasks tests/fixtures/sles16_benchmark_tasks.yaml \
  --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
  --out reports/sles16_scorecard.html -f markdown
```

### Offline Fixture Fallback (Works Anywhere Without `~/Documents/docbuild/target`)
```bash
# Clean DocBook fixture (PASS)
uv run docbuild-eval audit tests/fixtures/docbook -f markdown

# Broken fixture demonstrating silent-loss & leaked-placeholder detection (FAIL)
uv run docbuild-eval audit tests/fixtures/broken -f terminal

# Offline test suite & lint checks
uv run pytest
uv run ruff check && uv run ruff format --check
```

---

## 5-Slide Deck Outline

1. **Slide 1 — Why AI-Readiness Eval for `docbuild`?**
   - `openSUSE/docbuild` (`#800`) converts DocBook/DAPS and Antora HTML into Markdown + `llms.txt`.
   - Conversion alone can hide silent loss (stripped TOCs, broken tables/code blocks, leaked placeholders) or broken navigation.
   - Goal: deterministic quality gate + MCP testbed + agentic navigation benchmark.

2. **Slide 2 — 3-Layer Architecture**
   - **Layer 1 (`evaluator/`):** 100% offline, deterministic, zero MCP/LLM imports — ready to upstream to `docbuild`.
   - **Layer 2 (`mcp_server/`):** Read-only `FastMCP` server (`list_deliverables`, `get_llms_index`, `read_doc_markdown`, `search_docs`) with `Path.resolve()` containment.
   - **Layer 3 (`benchmark/`):** ≤ 2-hop navigation evaluator + single-file HTML AI-Readiness Scorecard.

3. **Slide 3 — Layer 1 Real-World SLES 16.1 Findings**
   - Evaluated 4 deliverables (`openSUSE/docbuild` `0.32.0` @ `52df7b727`): `100.0%` coverage across 12 `.md` files.
   - `64.1%`–`92.0%` token savings (`81.9%` avg across 8 non-license files; `68.4%` avg all 12 files).
   - `0` silent-loss errors, `0` `SILENT_LOSS_MAIN_TOC` (PR `#842`), and `0` per-file findings after PR `#855` fixed `MD_RAW_CATEGORY_ID`.
   - Surfaced `75` errors / `30` warnings / `58` info from multi-deliverable `llms.txt` duplication and auxiliary pages.

4. **Slide 4 — Layer 2 & Layer 3: MCP + Navigation Scorecard**
   - Read-only `FastMCP` server gives AI clients safe, structured access to `llms.txt` and `.md` files.
   - Layer 3 benchmark: `100.0%` navigation accuracy (`3/3` tasks) at `1.00` avg hops.
   - HTML Scorecard (`reports/sles16_scorecard.html`): `50.0 / 100` (Grade F) because `#856` duplicate URL errors clamp `audit_score` to `0.0`.

5. **Slide 5 — Upstream Impact & Next Steps**
   - Filed [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856) (multi-deliverable `llms.txt` duplication & frontmatter `categories` overwrite) and [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857) (malformed `[| <Product>]` titles & default indexing of `rh-*.md` / `doc-gfdl-license.md`).
   - Verified upstream fixes PR `#842` (main-page TOC preservation) and PR `#851` (SLES 16.1 Quickstart config).
   - Next: upstream `evaluator/` into `openSUSE/docbuild/tools/` (`#800`) with SARIF/JUnit CI integration.
