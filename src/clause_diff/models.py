"""Data models for clause parsing, alignment, and legal diff analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Severity = Literal["high", "medium", "low"]
ClauseStatus = Literal["unchanged", "modified", "added", "removed"]

SEVERITY_ORDER: dict[str, int] = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
}


@dataclass(frozen=True)
class Clause:
    """A single parsed section or clause from a policy or contract."""

    id: str
    number: str
    heading: str
    body: str
    raw_text: str
    start_line: int
    end_line: int
    index: int
    level: int = 1

    @property
    def label(self) -> str:
        """Human-readable clause label combining number and heading."""
        if self.number and self.heading:
            return f"{self.number} {self.heading}"
        if self.heading:
            return self.heading
        if self.number:
            return f"Clause {self.number}"
        return f"Clause {self.id}"

    @property
    def full_text(self) -> str:
        """Heading and body combined without section numbering."""
        parts = [part.strip() for part in (self.heading, self.body) if part.strip()]
        return "\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "heading": self.heading,
            "body": self.body,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "index": self.index,
            "level": self.level,
            "label": self.label,
        }


@dataclass(frozen=True)
class Finding:
    """A flagged high-impact semantic change within a clause diff."""

    category: str
    severity: Severity
    summary: str
    before: str | None = None
    after: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "severity": self.severity,
            "summary": self.summary,
            "before": self.before,
            "after": self.after,
            "detail": self.detail,
        }


@dataclass
class ClauseMatch:
    """Alignment result and change analysis for one clause pair or orphan."""

    status: ClauseStatus
    old_clause: Clause | None
    new_clause: Clause | None
    similarity: float
    renumbered: bool = False
    reordered: bool = False
    findings: list[Finding] = field(default_factory=list)
    word_diff: list[tuple[str, str]] = field(default_factory=list)

    @property
    def max_severity(self) -> str:
        if not self.findings:
            return "none"
        return max(
            (finding.severity for finding in self.findings),
            key=lambda sev: SEVERITY_ORDER.get(sev, 0),
        )

    def to_dict(self, include_word_diff: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "status": self.status,
            "similarity": round(self.similarity, 4),
            "renumbered": self.renumbered,
            "reordered": self.reordered,
            "max_severity": self.max_severity,
            "old_clause": self.old_clause.to_dict() if self.old_clause else None,
            "new_clause": self.new_clause.to_dict() if self.new_clause else None,
            "findings": [finding.to_dict() for finding in self.findings],
        }
        if include_word_diff:
            data["word_diff"] = [{"op": op, "text": text} for op, text in self.word_diff]
        return data


@dataclass
class DiffReport:
    """Complete comparison report between two document versions."""

    old_source: str
    new_source: str
    matches: list[ClauseMatch]
    old_clause_count: int
    new_clause_count: int

    @property
    def all_findings(self) -> list[tuple[ClauseMatch, Finding]]:
        results: list[tuple[ClauseMatch, Finding]] = []
        for match in self.matches:
            for finding in match.findings:
                results.append((match, finding))
        return results

    @property
    def max_severity(self) -> str:
        severities = [finding.severity for _, finding in self.all_findings]
        if not severities:
            return "none"
        return max(severities, key=lambda sev: SEVERITY_ORDER.get(sev, 0))

    def summary(self) -> dict[str, Any]:
        status_counts = {"unchanged": 0, "modified": 0, "added": 0, "removed": 0}
        renumbered = 0
        reordered = 0
        severity_counts = {"high": 0, "medium": 0, "low": 0}
        category_counts: dict[str, int] = {}

        for match in self.matches:
            status_counts[match.status] += 1
            if match.renumbered:
                renumbered += 1
            if match.reordered:
                reordered += 1
            for finding in match.findings:
                severity_counts[finding.severity] += 1
                category_counts[finding.category] = category_counts.get(finding.category, 0) + 1

        return {
            "old_clauses": self.old_clause_count,
            "new_clauses": self.new_clause_count,
            "unchanged": status_counts["unchanged"],
            "modified": status_counts["modified"],
            "added": status_counts["added"],
            "removed": status_counts["removed"],
            "renumbered": renumbered,
            "reordered": reordered,
            "total_findings": sum(severity_counts.values()),
            "findings_by_severity": severity_counts,
            "findings_by_category": dict(sorted(category_counts.items())),
            "max_severity": self.max_severity,
        }

    def to_dict(
        self,
        *,
        show_unchanged: bool = True,
        min_severity: str | None = None,
        include_word_diff: bool = False,
    ) -> dict[str, Any]:
        min_rank = SEVERITY_ORDER.get(min_severity, 0) if min_severity else 0
        filtered_matches: list[dict[str, Any]] = []
        for match in self.matches:
            if (
                not show_unchanged
                and match.status == "unchanged"
                and not match.renumbered
                and not match.reordered
            ):
                continue
            item = match.to_dict(include_word_diff=include_word_diff)
            if min_rank > 0:
                item["findings"] = [
                    f for f in item["findings"] if SEVERITY_ORDER.get(f["severity"], 0) >= min_rank
                ]
            filtered_matches.append(item)

        return {
            "old_source": self.old_source,
            "new_source": self.new_source,
            "summary": self.summary(),
            "matches": filtered_matches,
        }
