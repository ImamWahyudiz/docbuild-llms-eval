# `openSUSE/docbuild` PR & Epic `#800` Future-Proofing Research

**Date:** December 2, 2026
**Reference Epic:** [`openSUSE/docbuild#800` — Epic: LLMS Markdown Requirements](https://github.com/openSUSE/docbuild/issues/800)

This document summarizes active pull requests and open sub-issues in `openSUSE/docbuild` related to `llms.txt` and HTML → Markdown generation, and captures the concrete design requirements for `docbuild-llms-eval` so that our evaluator (Layer 1), MCP server (Layer 2), and benchmark (Layer 3) remain compatible and catch real-world issues.

---

## 1. Pull Requests Affecting `llms` Output

### PR `#842` (Merged 2026-12-02, `@sushant-suse`, Closes `#805`) — *feat(llms): preserve TOC only on main HTML pages*
- **Link:** <https://github.com/openSUSE/docbuild/pull/842>
- **Key changes:**
  - Parameterizes `DocBookHTMLCleaner` and `AntoraHTMLCleaner` with `keep_toc: bool = False`.
  - Detects main HTML entry pages via `index.html`, `<subdeliverable>` / `basefile` / `rootid` / `<prebuilt>` entry names, and DOM heuristics (`is_main_html_doc`: `article.documentation > section|div.(set|book|article)` for DocBook/DAPS, and `meta[name="page-role"]` / `body.home` for Antora).
  - Preserves in-body TOCs (`#toc`, `.toc`, `.table-of-contents`) on main entry pages for agent routing while unconditionally stripping navigation sidebars (`nav`, `aside`, `#_side-toc-overall`, `#_side-toc-page`, `.side-toc`, `.sidebar`) and stripping TOCs on non-main pages.
- **Implications for `docbuild-llms-eval`:**
  - **Implemented `SILENT_LOSS_MAIN_TOC`:** Layer 1 (`content_audit.py`) detects main HTML pages that contain an in-body TOC with links and warns if the generated Markdown contains no links, while allowing non-main pages to strip their TOC without warning.

---

### PR `#851` (Merged 2026-12-02, `@tomschr`) — *Fix Portal Config for Quickstart Guide*
- **Link:** <https://github.com/openSUSE/docbuild/pull/851>
- **Summary:** Fixes missing `DC-*` deliverable config in `etc/docbuild/config.d/sles/16.1.xml` reported during `#800` testing.

---

### PR `#854` (Merged 2026-12-02, `@masanta-s`, Fixes `#841`) — *Remove only the DC- prefix from DC file names*
- **Link:** <https://github.com/openSUSE/docbuild/pull/854>
- **Summary:** Replaces `str.lstrip("DC-")` with `str.removeprefix("DC-")` in `DeliverablePaths` and `DeliverableXMLView.basefile` so names like `DC-Container-guide` and `DC-Deployment` are not truncated to `ontainer-guide` / `eployment` in HTML/PDF/metadata paths.

---

### PR `#831` (DRAFT, `@tomschr`) — *Fix `#808`: Generate Markdown anchors and links*
- **Link:** <https://github.com/openSUSE/docbuild/pull/831>
- **Key changes:**
  - Converts relative links pointing to generated HTML pages into links to the corresponding `.md` files, preserving query parameters and `#fragment` anchors.
  - Links to excluded pages (`llms.exclude` / `llms.exclude_extra`) remain canonical `.html` links.
  - Preserves referenced fragment IDs in generated Markdown as HTML anchors (e.g., `<a id="...">`).
  - Falls back to HTML `<meta name="description">` when JSON-LD lacks a `description` field (JSON-LD takes precedence).
  - Resolves category IDs to display names in YAML frontmatter and omits unresolved categories.
  - Logs the Markdown output directory for each generation run.
- **Implications for `docbuild-llms-eval`:**
  - **Do not flag intentional `<a id="...">` anchors as raw HTML leakage.** Our Layer 1 HTML-leakage detector must whitelist `<a id="..."></a>` (and `<a name="..."></a>`) anchor tags.
  - **Link integrity validation** must handle `.md#fragment` links (resolving the target `.md` file and optionally verifying the fragment anchor exists) as well as canonical `.html` links for excluded pages.
  - **Frontmatter & metadata checks** should accept descriptions sourced from either JSON-LD or `<meta name="description">`, and verify that `categories` contains human-readable display names rather than raw `cat.*` IDs.

---

### PR `#833` (Merged 2026-12-02, `@ImamWahyudiz`) — *feat(llms): allow adjusting Markdown output directories via `paths.llms_result_dir_dyn`*
- **Link:** <https://github.com/openSUSE/docbuild/pull/833> (Closes `#819`)
- **Key changes:**
  - Adds `paths.llms_result_dir_dyn` (default `None`) supporting `{{lang}}`, `{{product}}`, `{{docset}}`, and `{{deliverable}}` placeholders in both `docbuild build run` and `docbuild build llms`.
  - Validates templates early during config loading.
  - Keeps generated `.md` paths, `<link rel="alternate" type="text/markdown">`, and `llms.txt` entries in sync.
  - Example: `{{lang}}/{{product}}/{{docset}}/{{deliverable}}` writes `DC-SLES-compose` for English SLES 16.1 to `en-us/sles/16.1/SLES-compose/index.md`.
- **Implications for `docbuild-llms-eval`:**
  - **Do not assume `.md` paths strictly mirror the source `.html` directory layout.**
  - Layer 1 HTML ↔ MD pairing should support resolving `.md` targets via `<link rel="alternate" type="text/markdown">` in HTML `<head>` and `llms.txt` entries, in addition to mirror-path matching under `--html-dir`.

---

### PR `#818` (Open, `@ajeetkasotiyaofficial-cell`) — *fix(llms): preserve symbolic links during Markdown generation (`#795`)*
- **Link:** <https://github.com/openSUSE/docbuild/pull/818>
- **Key changes:**
  - Preserves symbolic links (e.g., `index.html -> article-amd-sev.html`) as matching symbolic links (`index.md -> article-amd-sev.md`, or symlinked entry) in the Markdown output directory instead of duplicating files or corrupting links.
- **Implications for `docbuild-llms-eval`:**
  - **Layer 1 (`evaluator/`):** Detect and report dangling/broken symlinks as errors, and avoid double-counting symlinked `.md` files in coverage/token metrics.
  - **Layer 2 (`mcp_server/`):** Enforce root-directory containment **after** `Path.resolve()` on all file reads so symlinks pointing outside the configured root are rejected.

---

## 2. Open Sub-Issues under Epic `#800`

### Issue `#804` — *LLMS: Validate metadata from JSON-LD?*
- **Link:** <https://github.com/openSUSE/docbuild/issues/804>
- **Summary:** `docbuild build llms` ignores Portal Config and `daps metadata`, relying solely on JSON-LD (`TechArticle`, `headline`, `description`, `inLanguage`, `datePublished`, `about`, `mentions`) embedded in HTML. Typos or missing fields in JSON-LD are not currently caught early.
- **Implications for `docbuild-llms-eval`:**
  - Validate JSON-LD presence and key fields (`headline`/`name`, `description`, `inLanguage`, `datePublished`) in source HTML during Layer 1 audits, and check consistency against generated YAML frontmatter.

---

### Issue `#805` — *LLMS: Deal with content that is TOC only*
- **Link:** <https://github.com/openSUSE/docbuild/issues/805>
- **Summary:** Some HTML pages (especially landing `index.html` pages) contain only a Table of Contents. Stripping the TOC leaves an almost empty `.md` file containing only YAML frontmatter.
- **Implications for `docbuild-llms-eval`:**
  - Add a Layer 1 check that flags empty or near-empty Markdown bodies (e.g., body length below a threshold or zero headings/paragraphs after frontmatter), highlighting `index.md` routing pages specifically.

---

### Issue `#828` — *LLMS: Cloudnative Markdown*
- **Link:** <https://github.com/openSUSE/docbuild/issues/828>
- **Summary:** Real defects observed when running `docbuild build llms --only-md --all` on Cloudnative/Antora HTML trees:
  1. `deliverable_id` leaking into YAML frontmatter (should be removed).
  2. Raw category IDs (e.g., `cat.cloudnative.rancher`) in `categories` instead of display names.
  3. Malformed heading anchors such as `## [](#_components)Components`.
  4. Broken list items with blank lines inserted after `-` (e.g., `-\n\nAnalyzes the user's prompt...`).
  5. Unconverted raw HTML `<table>` blocks remaining in `.md` files.
- **Implications for `docbuild-llms-eval`:**
  - All five patterns above should be implemented as concrete Layer 1 static checks in `evaluator/content_audit.py` and covered in `tests/fixtures/broken/` and `tests/fixtures/antora/`.

---

## 3. Summary Checklist for `docbuild-llms-eval`

| Check / Capability | Source | Target Layer |
| :--- | :--- | :--- |
| Preserve in-body TOC links on main HTML pages (`SILENT_LOSS_MAIN_TOC`) | PR `#842`, Issue `#805` | Layer 1 |
| Whitelist intentional `<a id="...">` anchors; validate `.md#fragment` links | PR `#831` | Layer 1 |
| Support non-mirrored `.md` paths via `<link rel="alternate">` / `llms.txt` | PR `#833` | Layer 1 |
| Handle symlinks cleanly (no double-count, flag dangling, `resolve()` containment) | PR `#818` | Layer 1 & Layer 2 |
| Validate JSON-LD metadata & frontmatter consistency | Issue `#804`, PR `#831` | Layer 1 |
| Flag empty / TOC-only stripped `.md` bodies | Issue `#805` | Layer 1 |
| Catch `deliverable_id`, raw `cat.*` IDs, `## [](#...)` anchors, `-\n\n` lists, raw `<table>` | Issue `#828` | Layer 1 |
