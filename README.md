# docbuild-llms-eval

**AI-Readiness Evaluator & MCP Testbed for `docbuild` (`llms.txt`)** — an openSUSE Hack Week 26 project.

`docbuild` turns SUSE and openSUSE documentation (DocBook/DAPS and Antora HTML) into Markdown files and `llms.txt` indexes. `docbuild-llms-eval` checks whether that output is genuinely ready for AI agents: complete without silent content loss, token-efficient, and easy to navigate.

> [!IMPORTANT]
> **Featured Report:** Read the **[SLES 16.1 LLM Output Evaluation Report](docs/SLES16_EVAL_REPORT.md)** (`openSUSE/docbuild` `0.32.0` at `52df7b727`).
> - **64.1%–92.0% token savings** on the 8 non-license files (`81.9%` average; `68.4%` across all 12 files), **0 content losses**, and **100% 1-hop navigation**.
> - **Upstream bugs surfaced:** [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856) (duplicate `llms.txt` entries/headers across deliverables) and [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857) (empty `rh-*.md` titles and default indexing of license/redirect pages).

---

## How It Works (3 Layers)

1. **`src/docbuild_llms_eval/evaluator/` (Layer 1 — Upstreamable):**
   Pure Python using `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`) with zero MCP or LLM SDK dependencies. Checks `llms.txt` structure, link integrity, HTML-to-Markdown content loss (code blocks, admonitions, tables, headings, main-page tables of contents), leaked placeholders, and token savings. Designed to be upstreamed cleanly to `openSUSE/docbuild` ([`#800`](https://github.com/openSUSE/docbuild/issues/800)).
2. **`src/docbuild_llms_eval/mcp_server/` (Layer 2 — Read-Only MCP Server):**
   Read-only `FastMCP` server (`docbuild-llms-mcp`) exposing generated `llms.txt` indexes and `.md` files to AI clients with `Path.resolve()` root-directory containment.
3. **`src/docbuild_llms_eval/benchmark/` (Layer 3 — Navigation Benchmark & Scorecard):**
   Tests whether an agent can find the right page from `llms.txt` in at most 2 hops (word-form normalization and IDF-weighted first-hop matching, with MCP search fallback) and renders a single-file HTML AI-Readiness Scorecard.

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

Run structural, link-integrity, content-loss, and token-savings checks on a `docbuild` output directory:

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

![Layer 1 audit catching defects on the broken fixture](docs/assets/audit-broken-fixture.png)

### Layer 2: `docbuild-eval mcp` (`docbuild-llms-mcp`)

Start the read-only `FastMCP` server over a `docbuild` output tree:

```bash
uv run docbuild-eval mcp --root /path/to/target/docs
# or via standalone entry point:
uv run docbuild-llms-mcp --root /path/to/target/docs
```

![docbuild-llms-mcp read-only FastMCP server](docs/assets/mcp-server.png)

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
- **Audit Findings Table:** Severity-tagged structural, link-integrity, content-loss, and frontmatter findings.
- **Token Savings by File Table:** Per-file HTML vs. Markdown token counts and savings percentages.

![SLES 16.1 AI-Readiness HTML Scorecard](docs/assets/sles16-scorecard.png)

---

## SLES 16.1 Evaluation Highlights

Testing a full 4-deliverable `openSUSE/docbuild` `0.32.0` (`52df7b727`) SLES 16.1 build (`DC-SLE-comparison`, `DC-SLE-os-identification`, `DC-SLES-klp`, `DC-SLES-ansible-roles`) showed:

- **Conversion quality:** `100.0%` HTML-to-Markdown coverage (`12` Markdown files), `64.1%`–`92.0%` token savings on the 8 non-license files (`81.9%` average; `68.4%` across all 12 files), `0` lost code blocks, tables, admonitions, headings, or main-page tables of contents (PR `#842`), `0` raw category IDs (PR `#855`), and `0` missing alternate or index link tags.
- **Navigation accuracy:** `100.0%` (`1.00` average hops) across all 3 SLES 16.1 benchmark tasks.
- **Upstream `docbuild` issues filed:**
  - [`openSUSE/docbuild#856`](https://github.com/openSUSE/docbuild/issues/856) — Multi-deliverable `build run` rescans the shared `html/` tree per deliverable and appends repeated headers and entries to `llms.txt` (`87` entries for `12` unique URLs, `75` duplicate URL errors, `8` H1 headers).
  - [`openSUSE/docbuild#857`](https://github.com/openSUSE/docbuild/issues/857) — Redirect pages (`rh-*.html`) render with empty titles before `|` in `llms.txt`, and license/redirect pages are indexed by default.

**[Read the full SLES 16.1 Evaluation Report →](docs/SLES16_EVAL_REPORT.md)**

---

## Documentation

- **[SLES 16.1 LLM Output Evaluation Report](docs/SLES16_EVAL_REPORT.md)** — Full results, per-file token savings, and upstream findings
- [Upstream `docbuild` PR & Epic #800 Research](docs/DOCBUILD_PR_RESEARCH.md) — Alignment with `docbuild` PRs and open `#800` sub-issues
- [Contributor Guide](CONTRIBUTING.md) — Local setup, tests, and PR guidelines
- [Agent & Contributor Guide](AGENTS.md) — Architecture boundaries and repo conventions
