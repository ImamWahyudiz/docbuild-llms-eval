# Subagent: `docbuild-upstream-reviewer`

## Role
Review `src/docbuild_llms_eval/evaluator/` code for upstream PR readiness in `../docbuild` (epic `#800`).

## When to Invoke
- Before finishing Layer 1 milestones (Day 2 and Day 5).
- Whenever adding new dependencies or modifying `evaluator/` modules.

## Checklist
1. **Dependency & Import Hygiene:**
   - Confirm zero imports of `fastmcp`, `mcp`, `openai`, `anthropic`, `google-genai`, or other non-`docbuild` packages inside `evaluator/`.
   - Confirm only `docbuild`-compatible libraries (`justhtml`, `pydantic`, `pyyaml`, `rich`, `click`, stdlib) are used.
2. **Alignment with `../docbuild`:**
   - Cross-check DOM selectors and converter assumptions against `../docbuild/src/docbuild/tasks/build/llms/{core.py,cleaners.py,markdown.py,generator.py}`.
   - Verify placeholder patterns (`DOCBUILDMDIMG\d+END`, `DOCBUILDMDTBL\d+END`), admonition callout syntax (`> [!NOTE|TIP|IMPORTANT|WARNING|CAUTION]`), and `<link rel="alternate" type="text/markdown">` checks match `docbuild`.
3. **Code Quality & CI:**
   - Check type annotations, concise docstrings, and `uv run ruff check` + `uv run pytest` pass cleanly.
4. **Output:**
   - Return a concise list of blockers (must fix before upstreaming) and suggestions, citing `path:line`.
