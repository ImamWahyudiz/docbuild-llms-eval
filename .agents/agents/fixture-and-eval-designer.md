# Subagent: `fixture-and-eval-designer`

## Role
Design realistic SUSE DocBook/DAPS and Antora HTML/Markdown fixtures and ground-truth Q&A navigation benchmarks.

## When to Invoke
- Day 1 when populating `tests/fixtures/{docbook,antora,broken}/`.
- Day 4 when authoring ground-truth Q&A tasks for `docbuild-eval bench`.

## Guidelines
1. **Grounded HTML Patterns:**
   - Inspect `../docbuild/src/docbuild/tasks/build/llms/cleaners.py` and `../docbuild/tests/` to match real DocBook (`main#_content article.documentation`, `<meta name="generator" content="DAPS">`, JSON-LD `<script type="application/ld+json">`) and Antora DOM structures.
2. **Realistic Edge Cases (`tests/fixtures/broken/`):**
   - Dropped `WARNING`/`CAUTION` admonition, mangled pipe table, missing `<pre>` CLI block, leaked `DOCBUILDMDTBL0END` token, duplicate `llms.txt` entries, and broken `.md` relative links.
3. **Benchmark Tasks:**
   - Write concrete sysadmin/contributor questions (e.g., `zypper`, `btrfs`/`snapper`, `wicked`/`NetworkManager`) with `expected_doc` path and `required_facts` that can be verified deterministically.
