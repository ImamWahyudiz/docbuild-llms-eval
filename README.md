# docbuild-llms-eval

**AI-Readiness Evaluator & MCP Testbed for `docbuild` (`llms.txt`)** — an openSUSE Hack Week 26 project.

`docbuild` generates clean Markdown files and `llms.txt` indexes from SUSE/openSUSE documentation HTML trees (DocBook/DAPS and Antora). This project measures whether those outputs are genuinely **AI-ready**: free of silent information loss, token-efficient, and navigable by real AI agents via MCP.

## Architecture (3 Layers)

1. **`src/docbuild_llms_eval/evaluator/` (Layer 1 — Upstreamable):**
   Pure Python + `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`) with zero MCP/LLM dependencies. Audits `llms.txt` structure, link integrity, HTML→MD silent loss (code blocks, admonitions, tables), leaked placeholders, and token savings. Designed to be upstreamed cleanly to `docbuild/tools/` (epic `#800`).
2. **`src/docbuild_llms_eval/mcp_server/` (Layer 2 — Mini MCP Server):**
   Read-only `FastMCP` server (`docbuild-llms-mcp`) exposing generated `llms.txt` and `.md` deliverables to AI clients.
3. **`src/docbuild_llms_eval/benchmark/` (Layer 3 — Agentic Navigation Eval & Scorecard):**
   Tests whether an AI agent can locate the right doc page from `llms.txt` in ≤ 2 hops and outputs a single-file HTML AI-Readiness Scorecard.

## Quickstart

```bash
# Install core, dev, and optional MCP dependencies
uv sync --extra mcp

# Inspect CLI commands
uv run docbuild-eval --help

# Run unit tests and linter
uv run pytest
uv run ruff check
```

## Project Docs

- [Contributor Guide](CONTRIBUTING.md)
- [Product Requirements Document](docs/PRD.md)
- [5-Day Hack Week Execution Plan](docs/PLAN.md)
- [Agent & Contributor Guide](AGENTS.md)
