"""Command-line interface for clause-diff."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from clause_diff import __version__, compare_files, format_json, format_markdown, format_text
from clause_diff.analyzer import get_rules_catalog
from clause_diff.models import SEVERITY_ORDER
from clause_diff.parser import parse_file


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clause-diff",
        description=(
            "Clause-level Markdown and plain-text policy/contract comparator flagging "
            "obligation shifts, numeric cap edits, negation flips, and liability keyword changes."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    # compare subcommand
    cmp_parser = subparsers.add_parser(
        "compare",
        help="Compare two contract or policy files at the clause level.",
    )
    cmp_parser.add_argument("old_file", help="Path to the baseline agreement or policy file.")
    cmp_parser.add_argument("new_file", help="Path to the revised agreement or policy file.")
    cmp_parser.add_argument(
        "-f",
        "--format",
        choices=("markdown", "json", "text"),
        default="markdown",
        help="Output report format (default: markdown).",
    )
    cmp_parser.add_argument(
        "-o",
        "--output",
        help="Write the generated report to a file path instead of stdout.",
    )
    cmp_parser.add_argument(
        "--threshold",
        type=float,
        default=0.30,
        help="Minimum similarity score in [0.0, 1.0] to align two clauses (default: 0.30).",
    )
    cmp_parser.add_argument(
        "--min-severity",
        choices=("low", "medium", "high"),
        default=None,
        help="Only include findings at or above this severity level.",
    )
    cmp_parser.add_argument(
        "--show-unchanged",
        action="store_true",
        help="Include unchanged clauses in markdown/text output.",
    )
    cmp_parser.add_argument(
        "--include-word-diff",
        action="store_true",
        help="Include token-level word_diff chunks in JSON output.",
    )
    cmp_parser.add_argument(
        "--fail-on",
        choices=("none", "low", "medium", "high"),
        default="none",
        help="Exit with code 2 if any finding meets or exceeds this severity (default: none).",
    )

    # parse subcommand
    parse_parser = subparsers.add_parser(
        "parse",
        help="Split a single agreement or policy file into numbered clauses.",
    )
    parse_parser.add_argument("file", help="Path to the Markdown or plain-text file.")
    parse_parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    # rules subcommand
    rules_parser = subparsers.add_parser(
        "rules",
        help="Display built-in modal, negation, numeric, and liability keyword rules.",
    )
    rules_parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    return parser


def _write_output(content: str, output_path: str | None) -> None:
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    else:
        sys.stdout.write(content)


def _cmd_compare(args: argparse.Namespace) -> int:
    if not 0.0 <= args.threshold <= 1.0:
        sys.stderr.write("error: --threshold must be between 0.0 and 1.0\n")
        return 1

    old_path = Path(args.old_file)
    new_path = Path(args.new_file)
    for path in (old_path, new_path):
        if not path.is_file():
            sys.stderr.write(f"error: file not found: {path}\n")
            return 1

    try:
        report = compare_files(old_path, new_path, threshold=args.threshold)
    except OSError as exc:
        sys.stderr.write(f"error: unable to read input file: {exc}\n")
        return 1

    if args.format == "markdown":
        rendered = format_markdown(
            report,
            show_unchanged=args.show_unchanged,
            min_severity=args.min_severity,
        )
    elif args.format == "json":
        rendered = format_json(
            report,
            show_unchanged=True,
            min_severity=args.min_severity,
            include_word_diff=args.include_word_diff,
        )
    else:
        rendered = format_text(
            report,
            show_unchanged=args.show_unchanged,
            min_severity=args.min_severity,
        )

    try:
        _write_output(rendered, args.output)
    except OSError as exc:
        sys.stderr.write(f"error: unable to write output: {exc}\n")
        return 1

    if args.fail_on != "none":
        threshold_rank = SEVERITY_ORDER[args.fail_on]
        max_rank = SEVERITY_ORDER.get(report.max_severity, 0)
        if max_rank >= threshold_rank:
            return 2

    return 0


def _cmd_parse(args: argparse.Namespace) -> int:
    target = Path(args.file)
    if not target.is_file():
        sys.stderr.write(f"error: file not found: {target}\n")
        return 1

    try:
        clauses = parse_file(target)
    except OSError as exc:
        sys.stderr.write(f"error: unable to read file: {exc}\n")
        return 1

    if args.format == "json":
        payload = {
            "source": str(target),
            "clause_count": len(clauses),
            "clauses": [clause.to_dict() for clause in clauses],
        }
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        lines = [f"Parsed {len(clauses)} clause(s) from {target}:"]
        for clause in clauses:
            preview = clause.body.replace("\n", " ").strip()
            if len(preview) > 72:
                preview = preview[:69] + "..."
            lines.append(
                f"  [{clause.index + 1}] {clause.label} "
                f"(lines {clause.start_line}-{clause.end_line}): {preview}"
            )
        sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_rules(args: argparse.Namespace) -> int:
    catalog = get_rules_catalog()
    if args.format == "json":
        sys.stdout.write(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n")
        return 0

    lines: list[str] = ["Built-in clause-diff Detection Rules", "-" * 40, "", "Modal Tiers:"]
    for tier, phrases in catalog["modal_tiers"].items():
        lines.append(f"  {tier}: {', '.join(phrases)}")
    lines.append("")
    lines.append(f"Numeric Kinds: {', '.join(catalog['numeric_kinds'])}")
    lines.append("")
    lines.append(f"Negation Triggers ({len(catalog['negation_terms'])}):")
    lines.append(f"  {', '.join(catalog['negation_terms'])}")
    lines.append("")
    lines.append("Liability & Policy Keyword Groups:")
    for group, cfg in catalog["liability_keyword_groups"].items():
        lines.append(f"  {group} [{cfg['severity']}]: {', '.join(cfg['terms'])}")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "compare":
        return _cmd_compare(args)
    if args.command == "parse":
        return _cmd_parse(args)
    if args.command == "rules":
        return _cmd_rules(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
