"""Pydantic data models for Layer 1 docbuild llms.txt and Markdown audits."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, computed_field


class Severity(StrEnum):
    """Severity level for an audit finding."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class AuditFinding(BaseModel):
    """Single issue or observation discovered during an audit."""

    code: str
    severity: Severity
    message: str
    file_path: str | None = None
    line: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class LlmsEntry(BaseModel):
    """Parsed `- [title](url)` entry from an `llms.txt` index."""

    title: str
    url: str
    line: int
    section: str | None = None
    description: str | None = None


class IndexAuditResult(BaseModel):
    """Audit result for an `llms.txt` index and its HTML-to-Markdown coverage."""

    llms_txt_path: str
    exists: bool
    titles: list[str] = Field(default_factory=list)
    summaries: list[str] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    entries: list[LlmsEntry] = Field(default_factory=list)
    unique_urls: int = 0
    duplicate_urls: list[str] = Field(default_factory=list)
    broken_links: list[str] = Field(default_factory=list)
    total_md_files: int = 0
    total_html_files: int = 0
    html_to_md_coverage: float | None = None
    findings: list[AuditFinding] = Field(default_factory=list)


class FileAuditResult(BaseModel):
    """Audit result for a single Markdown file (optionally paired with source HTML)."""

    md_path: str
    html_path: str | None = None
    html_tokens: int | None = None
    md_tokens: int = 0
    token_savings_pct: float | None = None
    findings: list[AuditFinding] = Field(default_factory=list)


class AuditReport(BaseModel):
    """Aggregated Layer 1 audit report across index and content checks."""

    target_dir: str
    html_dir: str | None = None
    index_result: IndexAuditResult | None = None
    file_results: list[FileAuditResult] = Field(default_factory=list)

    def _all_findings(self) -> list[AuditFinding]:
        findings: list[AuditFinding] = []
        if self.index_result is not None:
            findings.extend(self.index_result.findings)
        for file_result in self.file_results:
            findings.extend(file_result.findings)
        return findings

    @computed_field
    @property
    def error_count(self) -> int:
        """Total number of error-severity findings."""
        return sum(1 for f in self._all_findings() if f.severity == Severity.ERROR)

    @computed_field
    @property
    def warning_count(self) -> int:
        """Total number of warning-severity findings."""
        return sum(1 for f in self._all_findings() if f.severity == Severity.WARNING)

    @computed_field
    @property
    def info_count(self) -> int:
        """Total number of info-severity findings."""
        return sum(1 for f in self._all_findings() if f.severity == Severity.INFO)

    @computed_field
    @property
    def passed(self) -> bool:
        """Return True when no error-severity findings were recorded."""
        return self.error_count == 0
