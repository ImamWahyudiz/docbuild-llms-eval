"""Layer 1 HTML-to-Markdown silent-loss, frontmatter, and token-efficiency auditor."""

from __future__ import annotations

from collections.abc import Sequence
from json import JSONDecodeError, loads
from pathlib import Path
from re import DOTALL, IGNORECASE, MULTILINE, compile  # noqa: A004
from typing import Any

from justhtml import JustHTML
from justhtml.dom import Node
from yaml import YAMLError, safe_load

from docbuild_llms_eval.evaluator.index_audit import (
    _locate_llms_txt,
    audit_index,
    build_html_md_pairs,
)
from docbuild_llms_eval.evaluator.models import (
    AuditFinding,
    AuditReport,
    FileAuditResult,
    Severity,
)

_FRONTMATTER_RE = compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", DOTALL)
_FENCED_CODE_RE = compile(r"```.*?```", DOTALL)
_FENCE_LINE_RE = compile(r"^\s*(?:>\s*)*```", MULTILINE)
_PLACEHOLDER_RE = compile(r"DOCBUILDMD(?:IMG|TBL)\d+END")
_RAW_HTML_TABLE_RE = compile(r"<table\b", IGNORECASE)
_MALFORMED_ANCHOR_RE = compile(r"^#{1,6}\s+\[\]\(#[^)]+\)", MULTILINE)
_BROKEN_LIST_RE = compile(r"^\s*[-*]\s*$\r?\n\r?\n\S", MULTILINE)
_CALLOUT_RE = compile(r"^\s*>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", MULTILINE)
_GFM_TABLE_SEP_RE = compile(
    r"^[ \t]*(?:>[ \t]*)*\|(?:[ \t]*:?-{1,}:?[ \t]*\|)+[ \t]*$",
    MULTILINE,
)
_GFM_TABLE_ROW_RE = compile(r"^[ \t]*(?:>[ \t]*)*\|.+\|[ \t]*$", MULTILINE)
_MD_HEADING_RE = compile(r"^#{1,6}[ \t]+\S", MULTILINE)
_EMPTY_HEADING_RE = compile(r"^#{1,6}[ \t]*$", MULTILINE)
_MD_LINK_RE = compile(r"(?<!!)\[[^\]]+\]\([^)]+\)")
_DOCBOOK_MAIN_SELECTORS = ", ".join(
    (
        "article.documentation > section.set",
        "article.documentation > section.book",
        "article.documentation > section.article",
        "article.documentation > div.set",
        "article.documentation > div.book",
        "article.documentation > div.article",
    )
)
_BOILERPLATE_PHRASES = (
    "skip to main content",
    "skip to navigation",
    "back to top",
    "jump to content",
    "on this page",
    "share this page",
    "documentation survey",
    "edit source document",
)
_ADMONITION_SELECTORS = (
    ".admonition",
    ".admonitionblock",
    "div.warning",
    "div.caution",
    "div.important",
    "div.note",
    "div.tip",
)
_CHROME_TAGS = frozenset({"nav", "header", "footer", "aside"})
_CHROME_CLASSES = frozenset({"toc", "toolbar", "bottom-pagination"})
_SIDEBAR_IDS = frozenset({"_side-toc-overall", "_side-toc-page"})
_SIDEBAR_CLASSES = frozenset({"side-toc", "sidebar"})


def estimate_tokens(text: str) -> int:
    """Estimate token count deterministically offline (~4 chars per token)."""
    if not text:
        return 0
    return max(1, round(len(text) / 4))


def parse_frontmatter(md_text: str) -> tuple[dict[str, Any] | None, str, list[AuditFinding]]:
    """Parse leading YAML frontmatter and validate docbuild metadata conventions."""
    findings: list[AuditFinding] = []
    match = _FRONTMATTER_RE.match(md_text)
    if not match:
        findings.append(
            AuditFinding(
                code="MD_MISSING_FRONTMATTER",
                severity=Severity.WARNING,
                message="Markdown file is missing YAML frontmatter.",
            )
        )
        return None, md_text, findings

    raw_yaml, body = match.group(1), match.group(2)
    try:
        parsed = safe_load(raw_yaml)
    except YAMLError as exc:
        findings.append(
            AuditFinding(
                code="MD_INVALID_FRONTMATTER",
                severity=Severity.ERROR,
                message=f"Invalid YAML frontmatter: {exc}",
            )
        )
        return None, body, findings

    if not isinstance(parsed, dict):
        findings.append(
            AuditFinding(
                code="MD_INVALID_FRONTMATTER",
                severity=Severity.ERROR,
                message="YAML frontmatter must be a mapping.",
            )
        )
        return None, body, findings

    title = parsed.get("title")
    if not isinstance(title, str) or not title.strip():
        findings.append(
            AuditFinding(
                code="MD_MISSING_FRONTMATTER_TITLE",
                severity=Severity.WARNING,
                message="YAML frontmatter is missing a non-empty 'title' field.",
            )
        )

    if "deliverable_id" in parsed:
        findings.append(
            AuditFinding(
                code="MD_FRONTMATTER_DELIVERABLE_ID",
                severity=Severity.WARNING,
                message="YAML frontmatter contains internal 'deliverable_id' field.",
            )
        )

    categories = parsed.get("categories")
    if isinstance(categories, list):
        raw_cats = [str(c) for c in categories if isinstance(c, str) and c.startswith("cat.")]
        if raw_cats:
            findings.append(
                AuditFinding(
                    code="MD_RAW_CATEGORY_ID",
                    severity=Severity.WARNING,
                    message=f"YAML frontmatter contains unresolved category ID(s): {raw_cats}",
                    details={"categories": raw_cats},
                )
            )

    return parsed, body, findings


def _check_json_ld(doc: JustHTML, html_path: Path) -> list[AuditFinding]:
    """Validate embedded JSON-LD metadata and description fallback (Issue #804 / PR #831)."""
    findings: list[AuditFinding] = []
    ld_script = doc.query_one('script[type="application/ld+json"]')
    raw_json = ld_script.to_text(strip=True) if ld_script else ""
    if not raw_json:
        findings.append(
            AuditFinding(
                code="HTML_MISSING_JSON_LD",
                severity=Severity.INFO,
                message="Source HTML has no JSON-LD metadata block.",
                file_path=str(html_path),
            )
        )
        return findings

    try:
        parsed = loads(raw_json)
    except JSONDecodeError as exc:
        findings.append(
            AuditFinding(
                code="HTML_INVALID_JSON_LD",
                severity=Severity.WARNING,
                message=f"Source HTML contains invalid JSON-LD: {exc}",
                file_path=str(html_path),
            )
        )
        return findings

    if not isinstance(parsed, dict):
        findings.append(
            AuditFinding(
                code="HTML_INVALID_JSON_LD",
                severity=Severity.WARNING,
                message="Source HTML JSON-LD block is not a JSON object.",
                file_path=str(html_path),
            )
        )
        return findings

    missing_fields: list[str] = []
    if not (str(parsed.get("headline") or "").strip() or str(parsed.get("name") or "").strip()):
        missing_fields.append("headline")

    has_desc = bool(str(parsed.get("description") or "").strip())
    if not has_desc:
        meta_desc = doc.query_one('meta[name="description"]')
        meta_content = (meta_desc.attrs.get("content") or "").strip() if meta_desc else ""
        if not meta_content:
            missing_fields.append("description")

    for req_field in ("inLanguage", "datePublished"):
        if not str(parsed.get(req_field) or "").strip():
            missing_fields.append(req_field)

    if missing_fields:
        findings.append(
            AuditFinding(
                code="HTML_MISSING_JSON_LD_FIELD",
                severity=Severity.INFO,
                message=f"Source HTML JSON-LD missing field(s): {', '.join(missing_fields)}.",
                file_path=str(html_path),
                details={"missing_fields": missing_fields},
            )
        )

    return findings


def _check_head_links(doc: JustHTML, html_path: Path) -> list[AuditFinding]:
    """Verify `<link rel='alternate' type='text/markdown'>` and `<link rel='index'>`."""
    has_alt_md = False
    has_index_txt = False
    for link in doc.query("head link"):
        attrs = getattr(link, "attrs", {}) or {}
        rel = str(attrs.get("rel", "")).lower().split()
        link_type = str(attrs.get("type", "")).lower()
        if "alternate" in rel and link_type == "text/markdown":
            has_alt_md = True
        if "index" in rel and link_type == "text/plain":
            has_index_txt = True

    missing: list[str] = []
    if not has_alt_md:
        missing.append("alternate(text/markdown)")
    if not has_index_txt:
        missing.append("index(text/plain)")

    if not missing:
        return []
    return [
        AuditFinding(
            code="HTML_MISSING_ALTERNATE_LINK",
            severity=Severity.WARNING,
            message=f"Source HTML <head> missing link tag(s): {', '.join(missing)}.",
            file_path=str(html_path),
            details={"missing_links": missing},
        )
    ]


def _is_in_chrome(node: Node, stop_at: Node) -> bool:
    """Return True if `node` or an ancestor before `stop_at` is navigation/chrome."""
    curr: Node | None = node
    while curr is not None and curr is not stop_at:
        name = (getattr(curr, "name", "") or "").lower()
        if name in _CHROME_TAGS:
            return True
        attrs = getattr(curr, "attrs", None) or {}
        classes = set(str(attrs.get("class", "")).split())
        if classes & _CHROME_CLASSES:
            return True
        curr = getattr(curr, "parent", None)
    return False


def _has_table_cells(table_node: Node) -> bool:
    """Return True if `table_node` contains at least one non-empty row of cells."""
    return bool(table_node.query("th") or table_node.query("td"))


def _is_main_html_doc(doc: JustHTML, html_path: Path) -> bool:
    """Detect whether an HTML file is a main entry page whose in-body TOC should be kept."""
    if html_path.name == "index.html":
        return True

    for meta in doc.query("meta"):
        attrs = getattr(meta, "attrs", None) or {}
        if (
            str(attrs.get("name", "")).lower() == "page-role"
            and "home" in str(attrs.get("content", "")).lower().split()
        ):
            return True

    body = doc.query_one("body")
    if body is not None:
        body_attrs = getattr(body, "attrs", None) or {}
        if "home" in str(body_attrs.get("class", "")).split():
            return True

    return doc.query_one(_DOCBOOK_MAIN_SELECTORS) is not None


def _is_in_sidebar_or_chrome(node: Node, stop_at: Node) -> bool:
    """Return True if `node` or an ancestor before `stop_at` is sidebar/chrome."""
    curr: Node | None = node
    while curr is not None and curr is not stop_at:
        name = (getattr(curr, "name", "") or "").lower()
        if name in _CHROME_TAGS:
            return True
        attrs = getattr(curr, "attrs", None) or {}
        node_id = str(attrs.get("id", ""))
        if node_id in _SIDEBAR_IDS:
            return True
        classes = set(str(attrs.get("class", "")).split())
        if classes & _SIDEBAR_CLASSES:
            return True
        curr = getattr(curr, "parent", None)
    return False


def _has_inbody_toc_links(main: Node) -> bool:
    """Return True if `main` contains an in-body TOC container with at least one link."""
    for toc_node in main.query("#toc, .toc, .table-of-contents"):
        if not _is_in_sidebar_or_chrome(toc_node, main) and toc_node.query("a[href]"):
            return True
    return False


def _inspect_html(
    html_path: Path,
    only_md: bool = False,
) -> tuple[int, int, int, int, int, int, bool, list[AuditFinding]]:
    """Inspect HTML main content and return counts, main-TOC flag, and findings."""
    html_text = html_path.read_text(encoding="utf-8")
    html_tokens = estimate_tokens(html_text)
    doc = JustHTML(html_text, sanitize=False)
    findings = _check_json_ld(doc, html_path)
    if not only_md:
        findings.extend(_check_head_links(doc, html_path))

    main = (
        doc.query_one("main#_content article.documentation")
        or doc.query_one("main article.doc")
        or doc.query_one("article.doc")
        or doc.query_one("main")
        or doc.query_one("article")
        or doc.query_one("body")
        or doc.root
    )

    code_count = sum(1 for node in main.query("pre") if not _is_in_chrome(node, main))

    admon_nodes: dict[int, Node] = {}
    for selector in _ADMONITION_SELECTORS:
        for node in main.query(selector):
            if not _is_in_chrome(node, main):
                admon_nodes[id(node)] = node
    admon_count = len(admon_nodes)

    admon_table_ids: set[int] = {id(node) for node in main.query(".admonitionblock > table")}
    data_tables = [
        tbl
        for tbl in main.query("table")
        if id(tbl) not in admon_table_ids and not _is_in_chrome(tbl, main) and _has_table_cells(tbl)
    ]
    table_count = len(data_tables)
    row_count = sum(len(list(tbl.query("tr"))) for tbl in data_tables)
    heading_count = sum(
        1
        for h in main.query("h1, h2, h3, h4, h5, h6")
        if not _is_in_chrome(h, main) and h.to_text(strip=True)
    )
    is_main_with_toc = _is_main_html_doc(doc, html_path) and _has_inbody_toc_links(main)

    return (
        html_tokens,
        code_count,
        admon_count,
        table_count,
        row_count,
        heading_count,
        is_main_with_toc,
        findings,
    )


def _check_body_defects(
    md_text: str,
    body: str,
    body_no_code: str,
    md_path: Path,
) -> list[AuditFinding]:
    """Check Markdown body for leaked tokens, empty sections, Issue #828 defects, and noise."""
    findings: list[AuditFinding] = []
    for match in _PLACEHOLDER_RE.finditer(md_text):
        findings.append(
            AuditFinding(
                code="MD_LEAKED_PLACEHOLDER",
                severity=Severity.ERROR,
                message=f"Leaked docbuild placeholder token: {match.group(0)}",
                file_path=str(md_path),
            )
        )

    if len(body.strip()) < 20:
        findings.append(
            AuditFinding(
                code="MD_EMPTY_BODY",
                severity=Severity.WARNING,
                message="Markdown body is empty or near-empty after frontmatter (Issue #805).",
                file_path=str(md_path),
            )
        )

    pattern_checks = (
        (
            _EMPTY_HEADING_RE,
            "MD_EMPTY_HEADING",
            Severity.WARNING,
            "Empty Markdown heading (e.g. '## ') found.",
        ),
        (
            _RAW_HTML_TABLE_RE,
            "MD_RAW_HTML_TABLE",
            Severity.ERROR,
            "Unconverted raw HTML <table> found in Markdown body (Issue #828).",
        ),
        (
            _MALFORMED_ANCHOR_RE,
            "MD_MALFORMED_ANCHOR",
            Severity.WARNING,
            "Malformed empty-link heading anchor '## [](#...)' found (Issue #828).",
        ),
        (
            _BROKEN_LIST_RE,
            "MD_BROKEN_LIST_ITEM",
            Severity.WARNING,
            "Broken list item spacing ('-\\n\\nText') found (Issue #828).",
        ),
    )
    for pattern, code, severity, message in pattern_checks:
        if pattern.search(body_no_code):
            findings.append(
                AuditFinding(
                    code=code,
                    severity=severity,
                    message=message,
                    file_path=str(md_path),
                )
            )

    lowered_body = body_no_code.lower()
    for phrase in _BOILERPLATE_PHRASES:
        if phrase in lowered_body:
            findings.append(
                AuditFinding(
                    code="MD_BOILERPLATE_LEAK",
                    severity=Severity.WARNING,
                    message=f"Suspected navigation/chrome boilerplate leaked: {phrase!r}",
                    file_path=str(md_path),
                )
            )
            break

    return findings


def _check_html_parity(
    md_path: Path,
    html_path: Path,
    md_tokens: int,
    body: str,
    body_no_code: str,
    only_md: bool,
) -> tuple[int, float | None, list[AuditFinding]]:
    """Compare HTML main content elements against Markdown and compute token savings."""
    (
        html_tokens,
        html_code,
        html_admon,
        html_tables,
        html_rows,
        html_headings,
        is_main_with_toc,
        findings,
    ) = _inspect_html(html_path, only_md=only_md)

    token_savings_pct = (
        round((1.0 - (md_tokens / html_tokens)) * 100.0, 2) if html_tokens > 0 else None
    )

    md_code = len(_FENCE_LINE_RE.findall(body)) // 2
    if md_code < html_code:
        findings.append(
            AuditFinding(
                code="SILENT_LOSS_CODE_BLOCK",
                severity=Severity.ERROR,
                message=f"Code block loss: HTML has {html_code}, Markdown has {md_code}.",
                file_path=str(md_path),
                details={"html_count": html_code, "md_count": md_code},
            )
        )

    md_admon = len(_CALLOUT_RE.findall(body_no_code))
    if md_admon < html_admon:
        findings.append(
            AuditFinding(
                code="SILENT_LOSS_ADMONITION",
                severity=Severity.ERROR,
                message=f"Admonition loss: HTML has {html_admon}, Markdown has {md_admon}.",
                file_path=str(md_path),
                details={"html_count": html_admon, "md_count": md_admon},
            )
        )

    md_tables = len(_GFM_TABLE_SEP_RE.findall(body_no_code))
    if md_tables < html_tables:
        findings.append(
            AuditFinding(
                code="SILENT_LOSS_TABLE",
                severity=Severity.ERROR,
                message=f"Table loss: HTML has {html_tables}, Markdown has {md_tables}.",
                file_path=str(md_path),
                details={"html_count": html_tables, "md_count": md_tables},
            )
        )
    elif html_rows > md_tables and md_tables > 0:
        total_pipe_rows = len(_GFM_TABLE_ROW_RE.findall(body_no_code))
        if total_pipe_rows <= 2 * md_tables:
            findings.append(
                AuditFinding(
                    code="SILENT_LOSS_TABLE_ROWS",
                    severity=Severity.WARNING,
                    message="GFM table appears to have no data rows compared to HTML.",
                    file_path=str(md_path),
                )
            )

    md_headings = len(_MD_HEADING_RE.findall(body_no_code))
    if html_headings > 0 and md_headings == 0:
        findings.append(
            AuditFinding(
                code="SILENT_LOSS_HEADING",
                severity=Severity.ERROR,
                message=f"Heading loss: HTML has {html_headings} heading(s), Markdown has 0.",
                file_path=str(md_path),
                details={"html_count": html_headings, "md_count": md_headings},
            )
        )

    if is_main_with_toc and _MD_LINK_RE.search(body_no_code) is None:
        findings.append(
            AuditFinding(
                code="SILENT_LOSS_MAIN_TOC",
                severity=Severity.WARNING,
                message=(
                    "Main HTML page had an in-body TOC, but generated Markdown contains "
                    "no links (PR #842 / Issue #805)."
                ),
                file_path=str(md_path),
            )
        )

    return html_tokens, token_savings_pct, findings


def audit_markdown_file(
    md_path: Path,
    html_path: Path | None = None,
    only_md: bool = False,
) -> FileAuditResult:
    """Audit a single Markdown file for silent loss, leakage, and token efficiency."""
    md_text = md_path.read_text(encoding="utf-8")
    md_tokens = estimate_tokens(md_text)

    _, body, findings = parse_frontmatter(md_text)
    for finding in findings:
        finding.file_path = str(md_path)

    body_no_code = _FENCED_CODE_RE.sub("", body)
    findings.extend(_check_body_defects(md_text, body, body_no_code, md_path))

    html_tokens: int | None = None
    token_savings_pct: float | None = None
    if html_path is not None and html_path.exists():
        html_tokens, token_savings_pct, parity_findings = _check_html_parity(
            md_path, html_path, md_tokens, body, body_no_code, only_md
        )
        findings.extend(parity_findings)

    return FileAuditResult(
        md_path=str(md_path),
        html_path=str(html_path) if html_path is not None and html_path.exists() else None,
        html_tokens=html_tokens,
        md_tokens=md_tokens,
        token_savings_pct=token_savings_pct,
        findings=findings,
    )


def _pair_html_file(md_file: Path, base_dir: Path, html_dir: Path) -> Path | None:
    """Find the source HTML file corresponding to a generated Markdown file."""
    rel = md_file.relative_to(base_dir)
    direct = html_dir / rel.with_suffix(".html")
    if direct.exists():
        return direct
    if rel.parts and rel.parts[0] == html_dir.name:
        trimmed = html_dir / Path(*rel.parts[1:]).with_suffix(".html")
        if trimmed.exists():
            return trimmed
    return None


def audit_directory(
    target_dir: Path,
    html_dir: Path | None = None,
    only_md: bool = False,
    exclude_patterns: Sequence[str] | None = None,
) -> AuditReport:
    """Run full Layer 1 index and content audit across a docbuild output directory."""
    resolved_target = target_dir.resolve()
    resolved_html = html_dir.resolve() if html_dir is not None else None

    index_result = audit_index(
        resolved_target,
        html_dir=resolved_html,
        exclude_patterns=exclude_patterns,
    )
    _, base_dir = _locate_llms_txt(resolved_target)

    unique_md_files: list[Path] = []
    seen_resolved: set[Path] = set()
    if base_dir.exists():
        for md_path in sorted(base_dir.rglob("*.md")):
            if md_path.is_symlink() and not md_path.exists():
                continue
            if md_path.is_file():
                real_path = md_path.resolve()
                if real_path not in seen_resolved:
                    seen_resolved.add(real_path)
                    unique_md_files.append(md_path)

    html_pairs = (
        build_html_md_pairs(
            resolved_html,
            base_dir,
            resolved_target,
            exclude_patterns=exclude_patterns,
        )
        if resolved_html is not None
        else {}
    )

    file_results: list[FileAuditResult] = []
    for md_path in unique_md_files:
        paired_html = html_pairs.get(md_path.resolve())
        if paired_html is None and resolved_html is not None:
            paired_html = _pair_html_file(md_path, base_dir, resolved_html)
        file_results.append(audit_markdown_file(md_path, html_path=paired_html, only_md=only_md))

    return AuditReport(
        target_dir=str(resolved_target),
        html_dir=str(resolved_html) if resolved_html is not None else None,
        index_result=index_result,
        file_results=file_results,
    )
