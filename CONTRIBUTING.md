# Contributing to `docbuild-llms-eval`

Welcome! `docbuild-llms-eval` is an **openSUSE Hack Week 26** project building an AI-Readiness Evaluator, MCP Testbed, and Navigation Scorecard for [`openSUSE/docbuild`](https://github.com/openSUSE/docbuild) (`llms.txt` + Markdown outputs, epic `#800`).

---

## 1. Quickstart (3 Commands)

Requires **Python >= 3.12** and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ImamWahyudiz/docbuild-llms-eval.git
cd docbuild-llms-eval

# 1. Install core, dev (pytest/ruff), and FastMCP extras
uv sync --extra mcp

# 2. Run the offline test suite
uv run pytest

# 3. Run linter and format check
uv run ruff check && uv run ruff format --check
```

---

## 2. Architecture & Critical Boundary

The codebase is organized into 3 clean layers:

1. **`src/docbuild_llms_eval/evaluator/` (Layer 1 — Upstreamable):**
   Pure Python + `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`).
   > **Hard Rule:** `evaluator/` **MUST NOT** import `fastmcp`, `mcp`, `jinja2`, or any LLM SDK (`openai`, `anthropic`, `google`, etc.). It must stay 100% deterministic and offline so it can be upstreamed cleanly to `openSUSE/docbuild` (epic `#800`). This is enforced in CI by `tests/test_upstream_hygiene.py`.
2. **`src/docbuild_llms_eval/mcp_server/` (Layer 2 — Mini MCP Server):**
   Read-only `FastMCP` server (`docbuild-llms-mcp`) exposing `llms.txt` and `.md` deliverables with strict `Path.resolve()` root-containment checks.
3. **`src/docbuild_llms_eval/benchmark/` (Layer 3 — Benchmark & HTML Scorecard):**
   2-hop navigation evaluator and single-file Jinja2 HTML AI-Readiness Scorecard.

---

## 3. Finding an Issue & Submitting a PR

1. Pick an open issue labeled **`good first issue`** or **`help wanted`** in [GitHub Issues](https://github.com/ImamWahyudiz/docbuild-llms-eval/issues) and leave a quick comment so nobody duplicates your work.
2. Branch off `main` using a descriptive name (`feat/...`, `fix/...`, `docs/...`, `test/...`).
3. Write unit tests for your change under `tests/` (offline using `tmp_path` or `tests/fixtures/`).
4. Verify locally before pushing:
   ```bash
   uv run pytest
   uv run ruff check
   uv run ruff format --check
   ```
5. Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
6. Open a Pull Request against `main`. CI (`lint-and-test` on Python 3.12 & 3.13) runs automatically on every PR.

---

## 4. Testing Against Real `docbuild` Outputs (Optional)

You can run the CLI directly against the included offline fixtures or a local `docbuild` build:

```bash
# Audit offline DocBook / broken fixtures
uv run docbuild-eval audit tests/fixtures/docbook --html-dir tests/fixtures/docbook
uv run docbuild-eval audit tests/fixtures/broken --html-dir tests/fixtures/broken

# Generate an HTML scorecard
uv run docbuild-eval bench tests/fixtures/docbook \
  --tasks tests/fixtures/docbook/benchmark_tasks.yaml \
  --html-dir tests/fixtures/docbook \
  --out reports/scorecard.html
```

For deeper background on upcoming `docbuild` changes, see:
- [docs/PRD.md](docs/PRD.md) — Product Requirements
- [docs/PLAN.md](docs/PLAN.md) — Execution Plan
- [docs/DOCBUILD_PR_RESEARCH.md](docs/DOCBUILD_PR_RESEARCH.md) — Active `openSUSE/docbuild` PRs & issues
- [AGENTS.md](AGENTS.md) — Agent & Developer Conventions
