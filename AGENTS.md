# AGENTS.md

Development guide for humans and AI agents working on `docbuild-llms-eval`.

## Repo Map

- `src/docbuild_llms_eval/cli.py` — `click` CLI entry point (`docbuild-eval`).
- `src/docbuild_llms_eval/evaluator/` — **Layer 1 (Upstreamable)**. Structural, link, silent-loss, and token-efficiency evaluator.
- `src/docbuild_llms_eval/mcp_server/` — **Layer 2**. Read-only `FastMCP` server (`docbuild-llms-mcp`).
- `src/docbuild_llms_eval/benchmark/` — **Layer 3**. Agentic navigation evaluator and Jinja2 HTML scorecard.
- `tests/` — Pytest suite and `tests/fixtures/` (DocBook/DAPS, Antora, and broken edge cases).
- `docs/PRD.md` and `docs/PLAN.md` — Requirements and 5-day Hack Week execution plan.
- `.agents/agents/` — Specialized subagent definitions for upstream review and fixture/eval design.

## Critical Architecture Boundary

`src/docbuild_llms_eval/evaluator/` **MUST NOT** import `fastmcp`, `mcp`, or any LLM SDK.
Keep it strictly on Python stdlib + `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`) so Layer 1 can be cleanly upstreamed to `../docbuild/tools/` (epic `#800`).

## Sibling `docbuild` Reference

When aligning checks with actual `docbuild` behavior, inspect the sibling repository at `../docbuild`:
- `../docbuild/src/docbuild/tasks/build/llms/core.py` (cleaners, GitHub callout conversion, `<link>` head injection)
- `../docbuild/src/docbuild/tasks/build/llms/markdown.py` (GFM pipe tables, `DOCBUILDMDIMG`/`DOCBUILDMDTBL` placeholders)
- `../docbuild/src/docbuild/tasks/build/llms/generator.py` (YAML frontmatter, `llms.txt` generation and append behavior)
- `../docbuild/src/docbuild/cli/cmd_build/cmd_llms.py` (`--only-md`, `--all`, doctype resolution)

## Setup & Verification Commands

Always run Python tools through `uv` (do not rely on global `python`):

```bash
uv sync --extra mcp
uv run pytest
uv run ruff check
uv run ruff format --check
uv run docbuild-eval --help
```

## Testing & Evaluation Rules

- **Layer 1 must be 100% deterministic and offline:** never make network requests or require API keys in `evaluator/` or unit tests.
- **Never fake evaluation scores:** benchmark outputs must reflect real measured counts, token estimates, and actual tool/retrieval results.
- **Path safety in MCP tools:** `mcp_server/` must resolve and enforce root-directory containment on all file reads.

## Commit Style

Use atomic commits following [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
