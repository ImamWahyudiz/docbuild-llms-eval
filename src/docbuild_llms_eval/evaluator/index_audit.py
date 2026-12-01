"""Layer 1 llms.txt index parser, link integrity checker, and coverage auditor."""

from __future__ import annotations

from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import Path
from re import MULTILINE, compile, sub  # noqa: A004
from urllib.parse import urlsplit

from justhtml import JustHTML

from docbuild_llms_eval.evaluator.models import (
    AuditFinding,
    IndexAuditResult,
    LlmsEntry,
    Severity,
)

_ENTRY_RE = compile(
    r"^\s*-\s+\[(?P<title>[^\]]*)\]\((?P<url>[^)\s]+)\)(?:\s*:\s*(?P<desc>.+))?\s*$"
)
_HEADING_RE = compile(r"^#{1,6}[ \t]+(.+)$", MULTILINE)
_ANCHOR_ATTR_RE = compile(r"""(?:id|name)\s*=\s*["']([^"']+)["']""")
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
    return urlsplit(url).path


def _slugify_heading(text: str) -> str:
    """Convert a Markdown heading into a GitHub-compatible anchor slug."""
    cleaned = sub(r"[^\w\s-]", "", text.strip().lower())
    return sub(r"\s+", "-", cleaned).strip("-")


def _fragment_exists(md_path: Path, fragment: str) -> bool:
    """Return True if `fragment` matches an HTML anchor or heading slug in `md_path`."""
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError:
        return False

    if fragment in _ANCHOR_ATTR_RE.findall(text):
        return True

    target_slug = fragment.lower()
    return any(_slugify_heading(heading) == target_slug for heading in _HEADING_RE.findall(text))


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
        candidates: list[Path] = []
        prefix = f"/{base_dir.name}/"
        if clean_path.startswith(prefix):
            candidates.append(base_dir / clean_path.removeprefix(prefix))
        candidates.append(target_root / rel)
        candidates.append(base_dir / rel)
        for candidate in candidates:
            if candidate.exists() or candidate.is_symlink():
                return candidate
        return candidates[0]

    return base_dir / clean_path


def _is_noise_entry(path_str: str) -> bool:
    name = Path(path_str).name
    return name in _NOISE_FILENAMES or (name.startswith("rh-") and name.endswith(".md"))


def _is_excluded_html(
    html_file: Path,
    html_dir: Path,
    exclude_patterns: Sequence[str] | None,
) -> bool:
    """Return True if `html_file` matches any glob in `exclude_patterns`."""
    if not exclude_patterns:
        return False
    rel_posix = html_file.relative_to(html_dir).as_posix()
    name = html_file.name
    return any(fnmatch(name, pat) or fnmatch(rel_posix, pat) for pat in exclude_patterns)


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
    """Extract `<link rel='alternate' type='text/markdown'>` href for the page `.md`."""
    try:
        doc = JustHTML(html_path.read_text(encoding="utf-8"), sanitize=False)
    except OSError:
        return None
    for link in doc.query('link[rel="alternate"][type="text/markdown"]'):
        href = link.attrs.get("href")
        if href and not urlsplit(href).path.rstrip("/").endswith("llms.txt"):
            return href
    return None


def _resolve_html_to_md(
    html_file: Path,
    html_dir: Path,
    base_dir: Path,
    target_dir: Path,
) -> Path | None:
    """Resolve a single HTML file to its matching `.md` path within `target_dir`."""
    alt_href = _extract_alternate_md_href(html_file)
    if alt_href:
        origins = (base_dir,) if alt_href.startswith("/") else (html_file.parent, base_dir)
        for origin in origins:
            cand = resolve_entry_path(alt_href, origin, target_dir)
            if cand is not None and cand.is_file() and cand.resolve().is_relative_to(target_dir):
                return cand.resolve()

    rel_html = html_file.relative_to(html_dir)
    for mirror in (
        base_dir / rel_html.with_suffix(".md"),
        base_dir / html_dir.name / rel_html.with_suffix(".md"),
    ):
        if mirror.is_file() and mirror.resolve().is_relative_to(target_dir):
            return mirror.resolve()

    return None


def build_html_md_pairs(
    html_dir: Path,
    base_dir: Path,
    target_dir: Path,
    exclude_patterns: Sequence[str] | None = None,
) -> dict[Path, Path]:
    """Map resolved Markdown paths to their corresponding source HTML paths."""
    pairs: dict[Path, Path] = {}
    if not html_dir.exists():
        return pairs

    for html_file in sorted(p for p in html_dir.rglob("*.html") if p.is_file()):
        if _is_excluded_html(html_file, html_dir, exclude_patterns):
            continue
        resolved_md = _resolve_html_to_md(html_file, html_dir, base_dir, target_dir)
        if resolved_md is not None:
            pairs.setdefault(resolved_md, html_file)

    return pairs


def _check_html_coverage(
    html_dir: Path,
    base_dir: Path,
    target_dir: Path,
    llms_txt_path: Path,
    exclude_patterns: Sequence[str] | None = None,
) -> tuple[int, float | None, list[AuditFinding]]:
    """Compute HTML-to-Markdown coverage and emit `HTML_UNCOVERED` findings."""
    findings: list[AuditFinding] = []
    unique_html: dict[Path, Path] = {}
    for html_file in sorted(p for p in html_dir.rglob("*.html") if p.is_file()):
        if not _is_excluded_html(html_file, html_dir, exclude_patterns):
            unique_html.setdefault(html_file.resolve(), html_file)

    total_html = len(unique_html)
    if total_html == 0:
        return 0, None, findings

    pairs = build_html_md_pairs(html_dir, base_dir, target_dir, exclude_patterns=exclude_patterns)
    covered_resolved = {html_path.resolve() for html_path in pairs.values()}

    for resolved_html, html_file in unique_html.items():
        if resolved_html not in covered_resolved:
            rel_html = html_file.relative_to(html_dir)
            findings.append(
                AuditFinding(
                    code="HTML_UNCOVERED",
                    severity=Severity.WARNING,
                    message=f"No matching Markdown file found for HTML page: {rel_html}",
                    file_path=str(html_file),
                    details={"llms_txt": str(llms_txt_path)},
                )
            )

    coverage = round((len(covered_resolved) / total_html) * 100.0, 2)
    return total_html, coverage, findings


def _check_llms_structure(
    titles: list[str],
    summaries: list[str],
    sections: list[str],
    llms_txt_path: Path,
) -> list[AuditFinding]:
    """Validate required `llms.txt` top-level heading, summary, and `## Files` section."""
    findings: list[AuditFinding] = []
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
    return findings


def _validate_local_entry_target(
    entry: LlmsEntry,
    resolved_target: Path,
    target_dir: Path,
    llms_txt_path: Path,
) -> tuple[bool, AuditFinding | None]:
    """Validate existence, containment, and `#fragment` of a resolved local link."""
    if not resolved_target.resolve().is_relative_to(target_dir):
        return False, AuditFinding(
            code="LLMS_BROKEN_LINK",
            severity=Severity.ERROR,
            message=f"Local link escapes target root in llms.txt: {entry.url}",
            file_path=str(llms_txt_path),
            line=entry.line,
        )
    if resolved_target.is_symlink() and not resolved_target.exists():
        return False, AuditFinding(
            code="LLMS_BROKEN_LINK",
            severity=Severity.ERROR,
            message=f"Broken symlink target in llms.txt: {entry.url}",
            file_path=str(llms_txt_path),
            line=entry.line,
        )
    if not resolved_target.exists():
        return False, AuditFinding(
            code="LLMS_BROKEN_LINK",
            severity=Severity.ERROR,
            message=f"Broken local link in llms.txt: {entry.url}",
            file_path=str(llms_txt_path),
            line=entry.line,
        )

    fragment = urlsplit(entry.url).fragment
    if fragment and resolved_target.is_file() and not _fragment_exists(resolved_target, fragment):
        return True, AuditFinding(
            code="LLMS_BROKEN_FRAGMENT",
            severity=Severity.WARNING,
            message=f"Fragment '#{fragment}' not found in target: {entry.url}",
            file_path=str(llms_txt_path),
            line=entry.line,
        )
    return True, None


def _audit_llms_entries(
    entries: list[LlmsEntry],
    base_dir: Path,
    target_dir: Path,
    llms_txt_path: Path,
) -> tuple[int, list[str], list[str], list[AuditFinding]]:
    """Audit all `- [title](url)` entries in `llms.txt`."""
    seen_urls: set[str] = set()
    duplicate_urls: list[str] = []
    broken_links: list[str] = []
    findings: list[AuditFinding] = []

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
            ok, target_finding = _validate_local_entry_target(
                entry, resolved_target, target_dir, llms_txt_path
            )
            if not ok:
                broken_links.append(entry.url)
            if target_finding is not None:
                findings.append(target_finding)

    return len(seen_urls), duplicate_urls, broken_links, findings


def audit_index(
    target_dir: Path,
    html_dir: Path | None = None,
    exclude_patterns: Sequence[str] | None = None,
) -> IndexAuditResult:
    """Audit `llms.txt` structure, link integrity, symlinks, and HTML-to-MD coverage."""
    target_dir = target_dir.resolve()
    llms_txt_path, base_dir = _locate_llms_txt(target_dir)

    if not llms_txt_path.exists():
        return IndexAuditResult(
            llms_txt_path=str(llms_txt_path),
            exists=False,
            findings=[
                AuditFinding(
                    code="LLMS_MISSING",
                    severity=Severity.ERROR,
                    message=f"llms.txt not found in {target_dir}",
                    file_path=str(llms_txt_path),
                )
            ],
        )

    titles, summaries, sections, entries = parse_llms_txt(llms_txt_path.read_text(encoding="utf-8"))
    findings = _check_llms_structure(titles, summaries, sections, llms_txt_path)
    unique_urls, duplicate_urls, broken_links, entry_findings = _audit_llms_entries(
        entries, base_dir, target_dir, llms_txt_path
    )
    findings.extend(entry_findings)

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
        total_html_files, coverage, cov_findings = _check_html_coverage(
            html_dir.resolve(),
            base_dir,
            target_dir,
            llms_txt_path,
            exclude_patterns=exclude_patterns,
        )
        findings.extend(cov_findings)

    return IndexAuditResult(
        llms_txt_path=str(llms_txt_path),
        exists=True,
        titles=titles,
        summaries=summaries,
        sections=sections,
        entries=entries,
        unique_urls=unique_urls,
        duplicate_urls=duplicate_urls,
        broken_links=broken_links,
        total_md_files=total_md_files,
        total_html_files=total_html_files,
        html_to_md_coverage=coverage,
        findings=findings,
    )
