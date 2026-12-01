"""Layer 1 HTML-to-Markdown silent-loss, frontmatter, and token-efficiency auditor."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from justhtml import JustHTML

from docbuild_llms_eval.evaluator.index_audit import _locate_llms_txt, audit_index
from docbuild_llms_eval.evaluator.models import (
    AuditFinding,
    AuditReport,
    FileAuditResult,
    Severity,
)

_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", re.DOTALL)
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_FENCE_LINE_RE = re.compile(r"^\s*```", re.MULTILINE)
_PLACEHOLDER_RE = re.compile(r"DOCBUILDMD(?:IMG|TBL)\d+END")
_RAW_HTML_TABLE_RE = re.compile(r"<table\b", re.IGNORECASE)
_MALFORMED_ANCHOR_RE = re.compile(r"^#{1,6}\s+\[\]\(#[^)]+\)", re.MULTILINE)
_BROKEN_LIST_RE = re.compile(r"^\s*[-*]\s*$\r?\n\r?\n\S", re.MULTILINE)
_CALLOUT_RE = re.compile(r"^>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", re.MULTILINE)
_GFM_TABLE_SEP_RE = re.compile(r"^\|[\s:|-]+\|$", re.MULTILINE)
_BOILERPLATE_PHRASES = (
    "skip to main content",
    "skip to navigation",
    "back to top",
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
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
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
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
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

    has_desc = bool(str(parsed.get("description") or "").strip())
    if not has_desc:
        meta_desc = doc.query_one('meta[name="description"]')
        meta_content = (meta_desc.attrs.get("content") or "").strip() if meta_desc else ""
        if not meta_content:
            findings.append(
                AuditFinding(
                    code="HTML_MISSING_JSON_LD_FIELD",
                    severity=Severity.INFO,
                    message="Source HTML lacks 'description' in both JSON-LD and <meta>.",
                    file_path=str(html_path),
                )
            )

    return findings


def _inspect_html(html_path: Path) -> tuple[int, int, int, int, list[AuditFinding]]:
    """Return `(html_tokens, code_count, admonition_count, table_count, findings)`."""
    html_text = html_path.read_text(encoding="utf-8")
    html_tokens = estimate_tokens(html_text)
    doc = JustHTML(html_text, sanitize=False)
    findings = _check_json_ld(doc, html_path)

    main = (
        doc.query_one("main#_content article.documentation")
        or doc.query_one("main")
        or doc.query_one("article")
        or doc.query_one("body")
        or doc.root
    )

    code_count = len(list(main.query("pre")))

    admon_nodes: dict[int, Any] = {}
    for selector in _ADMONITION_SELECTORS:
        for node in main.query(selector):
            admon_nodes[id(node)] = node
    admon_count = len(admon_nodes)

    admon_table_ids: set[int] = set()
    for node in main.query(".admonitionblock table"):
        admon_table_ids.add(id(node))

    table_count = sum(1 for tbl in main.query("table") if id(tbl) not in admon_table_ids)

    return html_tokens, code_count, admon_count, table_count, findings


def audit_markdown_file(md_path: Path, html_path: Path | None = None) -> FileAuditResult:
    """Audit a single Markdown file for silent loss, leakage, and token efficiency."""
    md_text = md_path.read_text(encoding="utf-8")
    md_tokens = estimate_tokens(md_text)

    _, body, findings = parse_frontmatter(md_text)
    for finding in findings:
        finding.file_path = str(md_path)

    body_no_code = _FENCED_CODE_RE.sub("", body)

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

    if _RAW_HTML_TABLE_RE.search(body_no_code):
        findings.append(
            AuditFinding(
                code="MD_RAW_HTML_TABLE",
                severity=Severity.ERROR,
                message="Unconverted raw HTML <table> found in Markdown body (Issue #828).",
                file_path=str(md_path),
            )
        )

    if _MALFORMED_ANCHOR_RE.search(body_no_code):
        findings.append(
            AuditFinding(
                code="MD_MALFORMED_ANCHOR",
                severity=Severity.WARNING,
                message="Malformed empty-link heading anchor '## [](#...)' found (Issue #828).",
                file_path=str(md_path),
            )
        )

    if _BROKEN_LIST_RE.search(body_no_code):
        findings.append(
            AuditFinding(
                code="MD_BROKEN_LIST_ITEM",
                severity=Severity.WARNING,
                message="Broken list item spacing ('-\\n\\nText') found (Issue #828).",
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

    html_tokens: int | None = None
    token_savings_pct: float | None = None

    if html_path is not None and html_path.exists():
        html_tokens, html_code, html_admon, html_tables, html_findings = _inspect_html(html_path)
        findings.extend(html_findings)

        if html_tokens > 0:
            token_savings_pct = round((1.0 - (md_tokens / html_tokens)) * 100.0, 2)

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


def audit_directory(target_dir: Path, html_dir: Path | None = None) -> AuditReport:
    """Run full Layer 1 index and content audit across a docbuild output directory."""
    resolved_target = target_dir.resolve()
    resolved_html = html_dir.resolve() if html_dir is not None else None

    index_result = audit_index(resolved_target, html_dir=resolved_html)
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

    file_results: list[FileAuditResult] = []
    for md_path in unique_md_files:
        paired_html = (
            _pair_html_file(md_path, base_dir, resolved_html) if resolved_html is not None else None
        )
        file_results.append(audit_markdown_file(md_path, html_path=paired_html))

    return AuditReport(
        target_dir=str(resolved_target),
        html_dir=str(resolved_html) if resolved_html is not None else None,
        index_result=index_result,
        file_results=file_results,
    )
