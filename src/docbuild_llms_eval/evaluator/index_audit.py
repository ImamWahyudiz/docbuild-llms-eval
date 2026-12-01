"""Layer 1 llms.txt index parser, link integrity checker, and coverage auditor."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from justhtml import JustHTML

from docbuild_llms_eval.evaluator.models import AuditFinding, IndexAuditResult, LlmsEntry, Severity

_ENTRY_RE = re.compile(
    r"^\s*-\s+\[(?P<title>[^\]]*)\]\((?P<url>[^)\s]+)\)(?:\s*:\s*(?P<desc>.+))?\s*$"
)
_NOISE_FILENAMES = ("doc-gfdl-license.md",)


def parse_llms_txt(content: str) -> tuple[list[str], list[str], list[str], list[LlmsEntry]]:
    """Parse an `llms.txt` file into titles, summaries, sections, and link entries."""
    titles: list[str] = []
    summaries: list[str] = []
    sections: list[str] = []
    entries: list[LlmsEntry] = []
    current_section: str | None = None

    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("# ") and not stripped.startswith("## "):
            titles.append(stripped[2:].strip())
        elif stripped.startswith("## "):
            current_section = stripped[3:].strip()
            sections.append(current_section)
        elif stripped.startswith("> "):
            summaries.append(stripped[2:].strip())
        elif match := _ENTRY_RE.match(raw_line):
            entries.append(
                LlmsEntry(
                    title=match.group("title").strip(),
                    url=match.group("url").strip(),
                    line=line_no,
                    section=current_section,
                    description=match.group("desc").strip() if match.group("desc") else None,
                )
            )

    return titles, summaries, sections, entries


def _normalize_local_url(url: str) -> str:
    """Strip query parameters and fragment identifiers from a URL."""
    parsed = urlsplit(url)
    return parsed.path


def resolve_entry_path(url: str, base_dir: Path, target_root: Path) -> Path | None:
    """Resolve a local `llms.txt` link target to a filesystem path, or None if external."""
    parsed = urlsplit(url)
    if parsed.scheme in {"http", "https", "mailto"}:
        return None

    clean_path = parsed.path
    if not clean_path:
        return None

    if clean_path.startswith("/"):
        rel = clean_path.lstrip("/")
        candidates = [
            target_root / rel,
            base_dir / rel,
        ]
        if base_dir.name == "docs" and clean_path.startswith("/docs/"):
            candidates.insert(0, base_dir / clean_path.removeprefix("/docs/"))
        for candidate in candidates:
            if candidate.exists() or candidate.is_symlink():
                return candidate
        return candidates[0]

    return base_dir / clean_path


def _is_noise_entry(path_str: str) -> bool:
    name = Path(path_str).name
    return name in _NOISE_FILENAMES or (name.startswith("rh-") and name.endswith(".md"))


def _locate_llms_txt(target_dir: Path) -> tuple[Path, Path]:
    """Return `(llms_txt_path, base_dir)` for `target_dir`."""
    direct = target_dir / "llms.txt"
    if direct.exists():
        return direct, target_dir
    docs_nested = target_dir / "docs" / "llms.txt"
    if docs_nested.exists():
        return docs_nested, target_dir / "docs"
    return direct, target_dir


def _count_unique_md_files(base_dir: Path) -> tuple[int, list[Path]]:
    """Count unique `.md` files under `base_dir` and return any dangling `.md` symlinks."""
    resolved_files: set[Path] = set()
    dangling_symlinks: list[Path] = []
    if not base_dir.exists():
        return 0, dangling_symlinks

    for path in base_dir.rglob("*.md"):
        if path.is_symlink() and not path.exists():
            dangling_symlinks.append(path)
            continue
        if path.is_file():
            resolved_files.add(path.resolve())

    return len(resolved_files), dangling_symlinks


def _extract_alternate_md_href(html_path: Path) -> str | None:
    """Extract `<link rel='alternate' type='text/markdown'>` href from an HTML file."""
    try:
        doc = JustHTML(html_path.read_text(encoding="utf-8"), sanitize=False)
    except OSError:
        return None
    link = doc.query_one('link[rel="alternate"][type="text/markdown"]')
    if link is None:
        return None
    return link.attrs.get("href")


def _check_html_coverage(
    html_dir: Path,
    base_dir: Path,
    target_dir: Path,
    llms_txt_path: Path,
) -> tuple[int, float | None, list[AuditFinding]]:
    """Compute HTML-to-Markdown coverage and emit `HTML_UNCOVERED` findings."""
    findings: list[AuditFinding] = []
    html_files = sorted(p for p in html_dir.rglob("*.html") if p.is_file())
    total_html = len(html_files)
    if total_html == 0:
        return 0, None, findings

    covered = 0
    for html_file in html_files:
        rel_html = html_file.relative_to(html_dir)
        mirror_md = base_dir / rel_html.with_suffix(".md")
        matched = mirror_md.exists()

        if not matched:
            alt_href = _extract_alternate_md_href(html_file)
            if alt_href:
                alt_target = resolve_entry_path(alt_href, html_file.parent, target_dir)
                if alt_target is None and alt_href.startswith("/"):
                    alt_target = resolve_entry_path(alt_href, base_dir, target_dir)
                if alt_target is not None and alt_target.exists():
                    matched = True

        if matched:
            covered += 1
        else:
            findings.append(
                AuditFinding(
                    code="HTML_UNCOVERED",
                    severity=Severity.WARNING,
                    message=f"No matching Markdown file found for HTML page: {rel_html}",
                    file_path=str(html_file),
                    details={"llms_txt": str(llms_txt_path)},
                )
            )

    coverage = round((covered / total_html) * 100.0, 2)
    return total_html, coverage, findings


def audit_index(target_dir: Path, html_dir: Path | None = None) -> IndexAuditResult:
    """Audit `llms.txt` structure, link integrity, symlinks, and HTML-to-MD coverage."""
    target_dir = target_dir.resolve()
    llms_txt_path, base_dir = _locate_llms_txt(target_dir)
    findings: list[AuditFinding] = []

    if not llms_txt_path.exists():
        findings.append(
            AuditFinding(
                code="LLMS_MISSING",
                severity=Severity.ERROR,
                message=f"llms.txt not found in {target_dir}",
                file_path=str(llms_txt_path),
            )
        )
        return IndexAuditResult(
            llms_txt_path=str(llms_txt_path),
            exists=False,
            findings=findings,
        )

    content = llms_txt_path.read_text(encoding="utf-8")
    titles, summaries, sections, entries = parse_llms_txt(content)

    if not titles:
        findings.append(
            AuditFinding(
                code="LLMS_MISSING_SECTION",
                severity=Severity.WARNING,
                message="llms.txt is missing a top-level '# <Title>' heading",
                file_path=str(llms_txt_path),
            )
        )
    elif len(titles) > 1:
        findings.append(
            AuditFinding(
                code="LLMS_DUPLICATE_HEADER",
                severity=Severity.WARNING,
                message=f"llms.txt contains {len(titles)} H1 '# ' headers (expected 1)",
                file_path=str(llms_txt_path),
                details={"titles": titles},
            )
        )

    if not summaries:
        findings.append(
            AuditFinding(
                code="LLMS_MISSING_SECTION",
                severity=Severity.WARNING,
                message="llms.txt is missing a '> <Summary>' blockquote",
                file_path=str(llms_txt_path),
            )
        )

    if "Files" not in sections:
        findings.append(
            AuditFinding(
                code="LLMS_MISSING_SECTION",
                severity=Severity.WARNING,
                message="llms.txt is missing a '## Files' section",
                file_path=str(llms_txt_path),
            )
        )

    seen_urls: set[str] = set()
    duplicate_urls: list[str] = []
    broken_links: list[str] = []

    for entry in entries:
        stripped_title = entry.title.strip()
        if not stripped_title or stripped_title.startswith("|"):
            findings.append(
                AuditFinding(
                    code="LLMS_EMPTY_TITLE",
                    severity=Severity.WARNING,
                    message=f"Empty or malformed link title {entry.title!r} for {entry.url}",
                    file_path=str(llms_txt_path),
                    line=entry.line,
                )
            )

        norm_url = _normalize_local_url(entry.url)
        if norm_url in seen_urls:
            duplicate_urls.append(entry.url)
            findings.append(
                AuditFinding(
                    code="LLMS_DUPLICATE_URL",
                    severity=Severity.ERROR,
                    message=f"Duplicate llms.txt entry URL: {entry.url}",
                    file_path=str(llms_txt_path),
                    line=entry.line,
                )
            )
        else:
            seen_urls.add(norm_url)

        if _is_noise_entry(norm_url):
            findings.append(
                AuditFinding(
                    code="LLMS_NOISE_ENTRY",
                    severity=Severity.INFO,
                    message=f"Noise/auxiliary page indexed in llms.txt: {entry.url}",
                    file_path=str(llms_txt_path),
                    line=entry.line,
                )
            )

        resolved_target = resolve_entry_path(entry.url, base_dir, target_dir)
        if resolved_target is not None:
            if resolved_target.is_symlink() and not resolved_target.exists():
                broken_links.append(entry.url)
                findings.append(
                    AuditFinding(
                        code="LLMS_BROKEN_LINK",
                        severity=Severity.ERROR,
                        message=f"Broken symlink target in llms.txt: {entry.url}",
                        file_path=str(llms_txt_path),
                        line=entry.line,
                    )
                )
            elif not resolved_target.exists():
                broken_links.append(entry.url)
                findings.append(
                    AuditFinding(
                        code="LLMS_BROKEN_LINK",
                        severity=Severity.ERROR,
                        message=f"Broken local link in llms.txt: {entry.url}",
                        file_path=str(llms_txt_path),
                        line=entry.line,
                    )
                )

    total_md_files, dangling_symlinks = _count_unique_md_files(base_dir)
    for symlink_path in dangling_symlinks:
        findings.append(
            AuditFinding(
                code="LLMS_BROKEN_SYMLINK",
                severity=Severity.ERROR,
                message=f"Dangling Markdown symlink: {symlink_path}",
                file_path=str(symlink_path),
            )
        )

    total_html_files = 0
    coverage: float | None = None
    if html_dir is not None:
        html_dir_resolved = html_dir.resolve()
        total_html_files, coverage, cov_findings = _check_html_coverage(
            html_dir_resolved, base_dir, target_dir, llms_txt_path
        )
        findings.extend(cov_findings)

    return IndexAuditResult(
        llms_txt_path=str(llms_txt_path),
        exists=True,
        titles=titles,
        summaries=summaries,
        sections=sections,
        entries=entries,
        unique_urls=len(seen_urls),
        duplicate_urls=duplicate_urls,
        broken_links=broken_links,
        total_md_files=total_md_files,
        total_html_files=total_html_files,
        html_to_md_coverage=coverage,
        findings=findings,
    )
