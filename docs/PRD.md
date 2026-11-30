# Product Requirements Document (PRD): `docbuild-llms-eval`

## 1. Context & Problem Statement

`docbuild` (openSUSE/SUSE's documentation build tool) has recently added `docbuild build llms` (`docbuild/src/docbuild/tasks/build/llms/`) to convert rendered HTML trees (DocBook/DAPS, Antora, and generic HTML) into LLM-friendly Markdown files and a root `llms.txt` index (tracked in `docbuild` epic `#800`).

Currently, `docbuild` has no automated evaluation suite for its `llms.txt` / Markdown pipeline (`tools/audit_suite.py` only audits metadata). As a result, several critical quality risks go undetected:

1. **Silent Information Loss (HTML → Markdown):**
   Technical documentation relies heavily on CLI code blocks (`zypper`, `btrfs`), admonition callouts (`WARNING`, `CAUTION`, `IMPORTANT`, `NOTE`, `TIP`), and configuration tables. If `cleaners.py`, `markdown.py`, or `core.py` drops or mangles these elements, an LLM reading the Markdown can give dangerous or incorrect sysadmin advice.
2. **Converter Leakage & Index Artifacts:**
   - `markdown.py` replaces images and tables with temporary tokens (`DOCBUILDMDIMG{n}END`, `DOCBUILDMDTBL{n}END`) before `to_markdown()`. Unreplaced tokens indicate conversion bugs.
   - `generator.py` appends (`open(..., "a")`) `- [title](url)` lines to `llms.txt`, creating duplicate-entry risks on repeated builds.
   - Unless `--only-md` is passed, `core.py` injects `<link rel="alternate" type="text/markdown">` and `<link rel="index" type="text/plain">` tags into HTML `<head>`—these links must match generated `.md` and `llms.txt` paths.
3. **Unknown Token Efficiency & Navigation Utility:**
   There is no measurement of token savings vs. raw HTML, boilerplate leakage (navigation/footer noise), or whether an AI agent can actually navigate `llms.txt` descriptions to find the right `.md` page without getting lost.

Because `documentation.suse.com/llms.txt` is not yet publicly live, evaluation must work against local `docbuild` outputs and self-contained HTML/MD fixtures.

## 2. Stakeholders & Target Users

- **`docbuild` Maintainers:** Tom Schraitle (`tomschr`) and Sushant Gaurav (`sushant-suse`), driving epic `#800`.
- **SUSE / openSUSE Documentation Contributors:** Need fast CI feedback when HTML→MD conversion degrades a deliverable.
- **AI / MCP Users & Agent Builders:** Need reliable `llms.txt` + `.md` artifacts consumable via MCP.

## 3. Architecture & Strict Layering

To keep Hack Week experimentation fast while maximizing upstream PR viability:

| Layer | Package | Allowed Dependencies | Upstream Target |
| :--- | :--- | :--- | :--- |
| **Layer 1: Evaluator** | `src/docbuild_llms_eval/evaluator/` | Python stdlib, `justhtml`, `pydantic`, `pyyaml`, `rich`, `click` | `docbuild/tools/` (epic `#800`) |
| **Layer 2: MCP Server** | `src/docbuild_llms_eval/mcp_server/` | Layer 1 + `fastmcp` (optional `[mcp]` extra) | Hack Week testbed (`docbuild-llms-mcp`) |
| **Layer 3: Benchmark & Scorecard** | `src/docbuild_llms_eval/benchmark/` | Layer 1 + Layer 2 + `jinja2` + optional LLM client | Hack Week demo & report |

**Hard Rule:** `evaluator/` MUST NEVER import `fastmcp` or any LLM SDK.

## 4. Functional Requirements

### Layer 1: Structural & Silent-Loss Evaluator (`docbuild-eval audit`)

1. **`llms.txt` Index Validation:**
   - Verify required structure (`# <Title>`, `> ...` summary, `## Files`, `- [title](url)` entries).
   - Detect duplicate entries/URLs (catching `open(..., "a")` append duplication).
   - Verify every local `.md` target exists and check coverage against source `.html` files (accounting for expected excludes).
2. **Markdown & `docbuild` Artifact Checks:**
   - Validate YAML frontmatter presence and required fields (`title`, etc.).
   - Scan `.md` files for leaked placeholder tokens (`DOCBUILDMDIMG\d+END`, `DOCBUILDMDTBL\d+END`).
   - Optionally verify `<link rel="alternate" type="text/markdown">` and `<link rel="index" type="text/plain">` in source HTML `<head>` when not in `--only-md` mode.
3. **HTML → Markdown Silent-Loss Audit (via `justhtml` DOM inspection):**
   - **Code blocks:** Compare count of `<pre>` / code blocks in HTML main content vs. fenced/indented code blocks in `.md`.
   - **Admonitions:** Compare count of DocBook/Antora admonition blocks (`WARNING`, `CAUTION`, `IMPORTANT`, `NOTE`, `TIP`) in HTML vs. GitHub callouts (`> [!WARNING]`, etc.) in `.md`.
   - **Tables:** Compare `<table>` count (and row/column sanity) in HTML main content vs. GFM pipe tables in `.md`.
   - **Heading hierarchy:** Verify top-level title and section headings are preserved without collapsing to empty text.
4. **Token Efficiency & Boilerplate Ratio:**
   - Compute deterministic token estimates (character/word-based heuristic or BPE-compatible estimator without heavy external downloads) for raw HTML vs. generated `.md` and report `% token savings`.
   - Flag suspected boilerplate leakage (e.g., leftover nav menus, copyright footers, or skip-to-content strings).
5. **CI-Friendly Output:**
   - Rich terminal summary table + machine-readable `--json` report + non-zero exit code on critical failures (broken links, leaked tokens, or silent loss above threshold).

### Layer 2: Mini MCP Server (`docbuild-llms-mcp` / `docbuild-eval mcp`)

Expose a local `docbuild` output directory over MCP (stdio transport) with read-only tools:
- `list_deliverables()` — list available `llms.txt` indexes / deliverables in the configured root.
- `get_llms_index(deliverable)` — return the `llms.txt` content for navigation.
- `read_doc_markdown(path)` — safely read a `.md` file (with path-traversal protection).
- `search_docs(query, deliverable?)` — keyword/heading search across generated `.md` files.

### Layer 3: Agentic Navigation Eval & AI-Readiness Scorecard (`docbuild-eval bench`)

1. **Navigation Benchmark:**
   - Given a set of ground-truth technical Q&A tasks (`question`, `expected_doc_path`, `required_facts`), evaluate whether an agent starting from `llms.txt` locates `expected_doc_path` within **≤ 2 hops** and retrieves the required facts.
   - Support a deterministic offline mode (heuristic/simulated retrieval) so `bench` runs in CI without API keys, plus an optional live-LLM mode.
2. **AI-Readiness Scorecard:**
   - Render a single-file HTML report (via `jinja2`) showing:
     - Overall **AI-Readiness Grade (A–F)** per deliverable
     - Token savings (HTML vs. Markdown)
     - Silent-loss alerts (exact file + missing element count)
     - Agent navigation accuracy & hop-count summary

## 5. Non-Functional Requirements

- **Python compatibility:** Python `>=3.12`, managed via `uv`.
- **Deterministic Layer 1:** `docbuild-eval audit` and its unit tests must run 100% offline with zero network calls or API keys.
- **Code quality:** Passes `uv run ruff check` and `uv run pytest`.

## 6. Out-of-Scope / Non-Goals

- Modifying `docbuild` core converter code directly inside this repository (fixes discovered here are reported and optionally upstreamed later).
- Crawling live `documentation.suse.com` in unit tests.
- Building a full multi-repo triage agent (handled separately if joining another Hack Week project).

## 7. Hack Week Demo Success Criteria

- `docbuild-eval audit` catches real/injected silent-loss issues on DocBook and Antora fixtures and outputs JSON + CLI summary.
- `docbuild-llms-mcp` connects to an MCP client and serves local `llms.txt` + `.md` files.
- `docbuild-eval bench` produces a clean single-file HTML AI-Readiness Scorecard ready for a 2-minute Friday demo.
