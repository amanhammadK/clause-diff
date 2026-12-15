"""Report formatters for Markdown redlines, JSON, and plain-text CLI output."""

from __future__ import annotations

import json
import re

from clause_diff.models import SEVERITY_ORDER, ClauseMatch, DiffReport, Finding


def _wrap_markdown_span(text: str, delimiter: str) -> str:
    """Wrap non-whitespace segments line-by-line so GFM delimiters render cleanly."""
    lines = text.split("\n")
    wrapped_lines: list[str] = []
    for line in lines:
        if not line.strip():
            wrapped_lines.append(line)
            continue
        match = re.match(r"^(\s*)(.*?)(\s*)$", line)
        assert match is not None
        lead, core, trail = match.group(1), match.group(2), match.group(3)
        wrapped_lines.append(f"{lead}{delimiter}{core}{delimiter}{trail}")
    return "\n".join(wrapped_lines)


def render_inline_redline(word_diff: list[tuple[str, str]]) -> str:
    """Render token-level word diff as GFM inline strikethrough + bold redline."""
    parts: list[str] = []
    prev_op: str | None = None
    for op, text in word_diff:
        if op == "equal":
            parts.append(text)
        elif op == "delete":
            parts.append(_wrap_markdown_span(text, "~~"))
        elif op == "insert":
            if (
                prev_op == "delete"
                and parts
                and not parts[-1].endswith((" ", "\n"))
                and not text.startswith((" ", "\n"))
            ):
                parts.append(" ")
            parts.append(_wrap_markdown_span(text, "**"))
        prev_op = op
    return "".join(parts).strip()


def _match_heading(match: ClauseMatch) -> str:
    if match.status == "added" and match.new_clause:
        return match.new_clause.label
    if match.status == "removed" and match.old_clause:
        return match.old_clause.label
    if match.old_clause and match.new_clause:
        if match.renumbered:
            old_num = match.old_clause.number or match.old_clause.id
            new_num = match.new_clause.number or match.new_clause.id
            title = match.new_clause.heading or match.old_clause.heading
            if title:
                return f"{old_num} -> {new_num} {title}"
            return f"Clause {old_num} -> {new_num}"
        return match.new_clause.label
    return "Clause"


def _match_badges(match: ClauseMatch) -> list[str]:
    badges = [match.status.upper()]
    if match.renumbered:
        badges.append("RENUMBERED")
    if match.reordered:
        badges.append("REORDERED")
    if match.max_severity != "none":
        badges.append(match.max_severity.upper())
    return badges


def _filter_findings(findings: list[Finding], min_severity: str | None) -> list[Finding]:
    if not min_severity:
        return findings
    min_rank = SEVERITY_ORDER.get(min_severity, 0)
    return [f for f in findings if SEVERITY_ORDER.get(f.severity, 0) >= min_rank]


def _escape_table_cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("|", "\\|").strip()


def format_markdown(
    report: DiffReport,
    *,
    show_unchanged: bool = False,
    min_severity: str | None = None,
) -> str:
    """Render a DiffReport as a Markdown redline report."""
    summary = report.summary()
    sev = summary["findings_by_severity"]
    lines: list[str] = [
        "# Clause Diff Report",
        "",
        f"- **Baseline:** `{report.old_source}` ({summary['old_clauses']} clauses)",
        f"- **Revised:** `{report.new_source}` ({summary['new_clauses']} clauses)",
        f"- **Highest Risk:** `{summary['max_severity'].upper()}`",
        "",
        "## Summary",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Modified clauses | {summary['modified']} |",
        f"| Added clauses | {summary['added']} |",
        f"| Removed clauses | {summary['removed']} |",
        f"| Unchanged clauses | {summary['unchanged']} |",
        f"| Renumbered clauses | {summary['renumbered']} |",
        f"| Reordered clauses | {summary['reordered']} |",
        f"| High-severity findings | {sev['high']} |",
        f"| Medium-severity findings | {sev['medium']} |",
        f"| Low-severity findings | {sev['low']} |",
        "",
    ]

    # Findings overview table
    indexed_findings: list[tuple[str, Finding]] = []
    for match in report.matches:
        heading = _match_heading(match)
        for finding in _filter_findings(match.findings, min_severity):
            indexed_findings.append((heading, finding))

    if indexed_findings:
        lines.extend(
            [
                "## Flagged Findings",
                "",
                "| Severity | Category | Clause | Finding |",
                "| --- | --- | --- | --- |",
            ]
        )
        for heading, finding in indexed_findings:
            lines.append(
                f"| `{finding.severity.upper()}` | `{finding.category}` | "
                f"{_escape_table_cell(heading)} | {_escape_table_cell(finding.summary)} |"
            )
        lines.append("")

    # Detailed clause-by-clause redline
    lines.append("## Clause-by-Clause Redline")
    lines.append("")

    displayed = 0
    for match in report.matches:
        is_structural_only = match.status == "unchanged" and (match.renumbered or match.reordered)
        if match.status == "unchanged" and not is_structural_only and not show_unchanged:
            continue

        displayed += 1
        heading = _match_heading(match)
        badges = " ".join(f"`[{b}]`" for b in _match_badges(match))
        lines.append(f"### {heading}")
        lines.append("")
        meta_parts = [badges]
        if match.old_clause and match.new_clause:
            meta_parts.append(f"Similarity: `{match.similarity:.2f}`")
            meta_parts.append(
                f"Lines: `{match.old_clause.start_line}-{match.old_clause.end_line}` -> "
                f"`{match.new_clause.start_line}-{match.new_clause.end_line}`"
            )
        elif match.old_clause:
            meta_parts.append(
                f"Old lines: `{match.old_clause.start_line}-{match.old_clause.end_line}`"
            )
        elif match.new_clause:
            meta_parts.append(
                f"New lines: `{match.new_clause.start_line}-{match.new_clause.end_line}`"
            )
        lines.append(" | ".join(meta_parts))
        lines.append("")

        findings = _filter_findings(match.findings, min_severity)
        if findings:
            lines.append("**Findings:**")
            for finding in findings:
                lines.append(
                    f"- `[{finding.severity.upper()}]` `{finding.category}`: {finding.summary}"
                )
            lines.append("")

        if match.status == "modified":
            redline = render_inline_redline(match.word_diff)
            quoted = "\n".join(f"> {ln}" if ln.strip() else ">" for ln in redline.splitlines())
            lines.append("**Redline:**")
            lines.append("")
            lines.append(quoted)
            lines.append("")
        elif match.status == "added" and match.new_clause:
            body_text = match.new_clause.full_text
            quoted = "\n".join(
                f"> {_wrap_markdown_span(ln, '**')}" if ln.strip() else ">"
                for ln in body_text.splitlines()
            )
            lines.append("**Added text:**")
            lines.append("")
            lines.append(quoted)
            lines.append("")
        elif match.status == "removed" and match.old_clause:
            body_text = match.old_clause.full_text
            quoted = "\n".join(
                f"> {_wrap_markdown_span(ln, '~~')}" if ln.strip() else ">"
                for ln in body_text.splitlines()
            )
            lines.append("**Removed text:**")
            lines.append("")
            lines.append(quoted)
            lines.append("")
        elif is_structural_only:
            lines.append("_Text unchanged; clause position or numbering changed._")
            lines.append("")

    if displayed == 0:
        lines.append("_No clause differences detected._")
        lines.append("")

    return "\n".join(lines)


def format_json(
    report: DiffReport,
    *,
    show_unchanged: bool = True,
    min_severity: str | None = None,
    include_word_diff: bool = False,
) -> str:
    """Serialize a DiffReport to formatted JSON."""
    payload = report.to_dict(
        show_unchanged=show_unchanged,
        min_severity=min_severity,
        include_word_diff=include_word_diff,
    )
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def format_text(
    report: DiffReport,
    *,
    show_unchanged: bool = False,
    min_severity: str | None = None,
) -> str:
    """Render a compact, terminal-friendly plain-text report."""
    summary = report.summary()
    sev = summary["findings_by_severity"]
    lines: list[str] = [
        f"Clause Diff: {report.old_source} -> {report.new_source}",
        "-" * 72,
        (
            f"Clauses: {summary['old_clauses']} -> {summary['new_clauses']} "
            f"(modified: {summary['modified']}, added: {summary['added']}, "
            f"removed: {summary['removed']}, unchanged: {summary['unchanged']})"
        ),
        (
            f"Structure: renumbered={summary['renumbered']}, reordered={summary['reordered']} | "
            f"Findings: high={sev['high']}, medium={sev['medium']}, low={sev['low']}"
        ),
        "",
    ]

    displayed = 0
    for match in report.matches:
        is_structural_only = match.status == "unchanged" and (match.renumbered or match.reordered)
        if match.status == "unchanged" and not is_structural_only and not show_unchanged:
            continue

        displayed += 1
        badges = " ".join(f"[{b}]" for b in _match_badges(match))
        heading = _match_heading(match)
        lines.append(f"{badges} {heading} (sim={match.similarity:.2f})")

        findings = _filter_findings(match.findings, min_severity)
        for finding in findings:
            lines.append(f"  - [{finding.severity.upper()}] {finding.category}: {finding.summary}")
        if not findings and match.status == "modified":
            lines.append("  - [INFO] Text modified with no high-risk rule triggers.")
        elif is_structural_only:
            lines.append("  - [INFO] Text unchanged; clause numbering or order changed.")
        lines.append("")

    if displayed == 0:
        lines.append("No clause differences detected.")

    return "\n".join(lines).rstrip() + "\n"
