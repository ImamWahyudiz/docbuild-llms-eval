# docbuild-llms-eval

**AI-Readiness Evaluator & MCP Testbed for `docbuild` (`llms.txt`)** — an openSUSE Hack Week 26 project.

`docbuild` generates clean Markdown files and `llms.txt` indexes from SUSE/openSUSE documentation HTML trees (DocBook/DAPS and Antora). This project measures whether those outputs are genuinely **AI-ready**: free of silent information loss, token-efficient, and navigable by real AI agents via MCP.

---

## Architecture (3 Layers)

1. **`src/docbuild_llms_eval/evaluator/` (Layer 1 — Upstreamable):**
   Pure Python + `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`) with zero MCP/LLM dependencies. Audits `llms.txt` structure, link integrity, HTML→MD silent loss (code blocks, admonitions, tables, headings, main-page TOCs), leaked placeholders, and token savings. Designed to be upstreamed cleanly to `openSUSE/docbuild` (epic `#800`).
2. **`src/docbuild_llms_eval/mcp_server/` (Layer 2 — Mini MCP Server):**
   Read-only `FastMCP` server (`docbuild-llms-mcp`) exposing generated `llms.txt` and `.md` deliverables to AI clients with `Path.resolve()` root-containment enforcement.
3. **`src/docbuild_llms_eval/benchmark/` (Layer 3 — Agentic Navigation Eval & Scorecard):**
   Tests whether an AI agent can locate the right doc page from `llms.txt` in ≤ 2 hops (with inflection-normalized, IDF-weighted Hop 1 matching + Hop 2 MCP search fallback) and outputs a single-file HTML AI-Readiness Scorecard.

---

## Quickstart

```bash
# Install core, dev, and optional MCP dependencies
uv sync --extra mcp

# Inspect CLI commands
uv run docbuild-eval --help

# Run offline unit tests and linter
uv run pytest
uv run ruff check && uv run ruff format --check
```

---

## CLI Usage

### Layer 1: `docbuild-eval audit`

Run structural, link-integrity, silent-loss, and token-efficiency checks on a `docbuild` output directory:

```bash
# Rich terminal report (default)
uv run docbuild-eval audit /path/to/target/docs \
  --html-dir /path/to/target/en-us/sles/16.1/html \
  --exclude doc-gfdl-license.html

# Pipe JSON directly to jq
uv run docbuild-eval audit /path/to/target/docs -f json | jq '.error_count, .warning_count'

# Generate Markdown, SARIF 2.1.0, JUnit XML, and CSV in a single run
uv run docbuild-eval audit /path/to/target/docs \
  --html-dir /path/to/target/en-us/sles/16.1/html \
  -f markdown -o reports/audit.md \
  --export sarif=reports/audit.sarif \
  --export junit=reports/audit.xml \
  --export csv=reports/audit.csv
```

Supported `-f/--format` values: `terminal`, `json`, `markdown`, `sarif`, `csv`, `junit`.  
Useful flags: `--only-md` (skip `<link rel="alternate">` checks), `--strict` (exit non-zero on warnings), `--exclude <glob>`, `--json-out <path>`.

Sample output (`uv run docbuild-eval audit tests/fixtures/docbook -f markdown`):

```markdown
# docbuild-llms-eval Audit Report

- **Status:** PASS
- **Target:** `tests/fixtures/docbook`
- **Errors:** 0 | **Warnings:** 0 | **Info:** 0
- **Index:** `tests/fixtures/docbook/llms.txt` (exists=True, entries=2, unique_urls=2, md_files=2, coverage=n/a)

## Markdown Files

| File | MD Tokens | HTML Tokens | Savings | Findings |
| :--- | ---: | ---: | ---: | ---: |
| `index.md` | 82 | - | - | 0 |
| `rollback.md` | 77 | - | - | 0 |
```

### Layer 2: `docbuild-eval mcp` (`docbuild-llms-mcp`)

Start the read-only `FastMCP` server over a `docbuild` output tree:

```bash
uv run docbuild-eval mcp --root /path/to/target/docs
# or via standalone entry point:
uv run docbuild-llms-mcp --root /path/to/target/docs
```

Exposed read-only MCP tools:
- `list_deliverables` — list available deliverable directories and `llms.txt` locations.
- `get_llms_index` — read the `llms.txt` index for the root or a specific deliverable.
- `read_doc_markdown` — safely read a `.md` file inside `--root` (rejects path traversal and symlink escapes).
- `search_docs` — keyword search across indexed `.md` files with snippet previews.

Example MCP client config (`stdio`):

```json
{
  "mcpServers": {
    "docbuild-llms": {
      "command": "uv",
      "args": ["run", "--extra", "mcp", "--directory", "/path/to/docbuild-llms-eval", "docbuild-eval", "mcp", "--root", "/path/to/target/docs"]
    }
  }
}
```

### Layer 3: `docbuild-eval bench`

Run the deterministic agentic navigation benchmark and generate a single-file HTML AI-Readiness Scorecard:

```bash
uv run docbuild-eval bench /path/to/target/docs \
  --tasks tests/fixtures/sles16_benchmark_tasks.yaml \
  --html-dir /path/to/target/en-us/sles/16.1/html \
  --out reports/scorecard.html \
  -f markdown
```

Supported `-f/--format` values for `bench`: `terminal`, `json`, `markdown`, `csv`.

The generated single-file HTML scorecard (`reports/scorecard.html`) includes:
- **KPI Summary Cards:** Composite AI-Readiness Grade (`A`–`F`), Composite Score (`0–100`), Navigation Accuracy, Average Hops, Average Token Savings, and Audit Errors / Warnings.
- **Navigation Benchmark Table:** Per-task results (`ID`, `Question`, `Expected`, `Selected`, `Hops`, `Status`).
- **Audit Findings Table:** Severity-tagged structural, link-integrity, silent-loss, and frontmatter findings.
- **Token Savings by File Table:** Per-file HTML vs. Markdown token counts and savings percentages.

---

## Real-World SLES 16.1 Evaluation Highlights

Running `docbuild-eval` against a full 4-deliverable `openSUSE/docbuild` `0.32.0` (`52df7b727`) SLES 16.1 build (`DC-SLE-comparison`, `DC-SLE-os-identification`, `DC-SLES-klp`, `DC-SLES-ansible-roles`) demonstrated:

- **Conversion quality:** `100.0%` HTML→MD coverage (`12` Markdown files), `64.1%`–`92.0%` token savings (`81.9%` avg across 8 non-license files; `68.4%` avg all 12 files), `0` silent-loss errors, `0` `SILENT_LOSS_MAIN_TOC` findings (PR `#842`), `0` `MD_RAW_CATEGORY_ID` findings (PR `#855` resolved raw `cat.*` IDs), and `0` missing `<link rel="alternate">` tags.
- **Navigation accuracy:** `100.0%` (`1.00` avg hops) across the SLES 16.1 task suite.
- **Upstream `docbuild` bugs surfaced and filed:**
  - [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856) — Multi-deliverable `build run` rescans the shared `html/` tree per deliverable, appending duplicate `llms.txt` entries/headers (`87` entries for `12` unique URLs, `75` duplicate URL errors, `8` H1 headers).
  - [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857) — `rh-*.html` pages render with malformed `[| <Product>]` titles in `llms.txt`, and `rh-*.md` / `doc-gfdl-license.md` are indexed by default.

See the full write-up in [SLES 16.1 Evaluation Report](docs/SLES16_EVAL_REPORT.md).

---

## Project Docs

- [SLES 16.1 Evaluation Report](docs/SLES16_EVAL_REPORT.md)
- [Demo Walkthrough Script](docs/DEMO_SCRIPT.md)
- [Hack Week 26 Close Report](docs/HACKWEEK_CLOSE_REPORT.md)
- [Upstream `docbuild` PR & Epic #800 Research](docs/DOCBUILD_PR_RESEARCH.md)
- [Contributor Guide](CONTRIBUTING.md)
- [Product Requirements Document](docs/PRD.md)
- [5-Day Hack Week Execution Plan](docs/PLAN.md)
- [Agent & Contributor Guide](AGENTS.md)
