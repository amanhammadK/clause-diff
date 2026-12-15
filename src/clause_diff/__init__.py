"""clause_diff: Clause-level Markdown and plain-text contract/policy comparator."""

from __future__ import annotations

from pathlib import Path

from clause_diff.aligner import align_clauses
from clause_diff.analyzer import compare_clauses, get_rules_catalog
from clause_diff.models import Clause, ClauseMatch, DiffReport, Finding
from clause_diff.parser import parse_document, parse_file
from clause_diff.reporter import format_json, format_markdown, format_text, render_inline_redline

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Clause",
    "ClauseMatch",
    "DiffReport",
    "Finding",
    "align_clauses",
    "compare_clauses",
    "compare_files",
    "compare_texts",
    "format_json",
    "format_markdown",
    "format_text",
    "get_rules_catalog",
    "parse_document",
    "parse_file",
    "render_inline_redline",
]


def compare_texts(
    old_text: str,
    new_text: str,
    *,
    old_source: str = "baseline",
    new_source: str = "revised",
    threshold: float = 0.30,
) -> DiffReport:
    """Parse, align, and analyze two agreement/policy strings."""
    old_clauses = parse_document(old_text)
    new_clauses = parse_document(new_text)
    return compare_clauses(
        old_clauses,
        new_clauses,
        old_source=old_source,
        new_source=new_source,
        threshold=threshold,
    )


def compare_files(
    old_path: str | Path,
    new_path: str | Path,
    *,
    threshold: float = 0.30,
) -> DiffReport:
    """Read, parse, align, and analyze two agreement/policy files."""
    old_p = Path(old_path)
    new_p = Path(new_path)
    old_clauses = parse_file(old_p)
    new_clauses = parse_file(new_p)
    return compare_clauses(
        old_clauses,
        new_clauses,
        old_source=str(old_p),
        new_source=str(new_p),
        threshold=threshold,
    )
