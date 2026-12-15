"""Tests for Markdown/JSON/text reporters and CLI subcommands & exit codes."""

from __future__ import annotations

import json
from pathlib import Path

from clause_diff import compare_texts, format_json, format_markdown, format_text
from clause_diff.cli import main

BASELINE_CONTRACT = """# SaaS Agreement

## 1. Payment Terms
Customer shall pay all undisputed invoices within 30 days.

## 2. Liability Cap
Provider's aggregate liability shall not exceed $50,000.

## 3. Confidentiality
Each party shall protect Confidential Information.
"""

REVISED_CONTRACT = """# SaaS Agreement

## 1. Confidentiality
Each party shall protect Confidential Information.

## 2. Payment Terms
Customer may pay all undisputed invoices within 60 days.

## 3. Liability Cap
Provider's aggregate liability shall not exceed $5,000 and excludes consequential damages.
"""


def test_markdown_reporter_includes_summary_findings_and_redline() -> None:
    report = compare_texts(
        BASELINE_CONTRACT, REVISED_CONTRACT, old_source="v1.md", new_source="v2.md"
    )
    md = format_markdown(report)
    assert "# Clause Diff Report" in md
    assert "## Flagged Findings" in md
    assert "## Clause-by-Clause Redline" in md
    assert "~~$50,000~~ **$5,000 and excludes consequential damages**" in md
    assert "`[RENUMBERED]`" in md


def test_json_reporter_is_valid_and_supports_word_diff() -> None:
    report = compare_texts(BASELINE_CONTRACT, REVISED_CONTRACT)
    raw = format_json(report, include_word_diff=True)
    data = json.loads(raw)
    assert data["summary"]["modified"] == 2
    assert data["summary"]["findings_by_severity"]["high"] >= 3
    assert any("word_diff" in m for m in data["matches"])


def test_text_reporter_outputs_compact_summary() -> None:
    report = compare_texts(BASELINE_CONTRACT, REVISED_CONTRACT)
    text = format_text(report)
    assert "Clause Diff:" in text
    assert "[MODIFIED]" in text
    assert "numeric_change" in text


def test_cli_compare_markdown_json_and_output_file(tmp_path: Path, capsys: object) -> None:
    v1 = tmp_path / "v1.md"
    v2 = tmp_path / "v2.md"
    out_md = tmp_path / "redline.md"
    v1.write_text(BASELINE_CONTRACT, encoding="utf-8")
    v2.write_text(REVISED_CONTRACT, encoding="utf-8")

    code = main(["compare", str(v1), str(v2), "--format", "markdown", "-o", str(out_md)])
    assert code == 0
    content = out_md.read_text(encoding="utf-8")
    assert "# Clause Diff Report" in content
    assert "modal_shift" in content

    code_json = main(["compare", str(v1), str(v2), "--format", "json"])
    assert code_json == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    parsed = json.loads(captured.out)
    assert parsed["summary"]["modified"] == 2


def test_cli_fail_on_gate_exit_codes(tmp_path: Path, capsys: object) -> None:
    v1 = tmp_path / "v1.md"
    v2 = tmp_path / "v2.md"
    v1.write_text(BASELINE_CONTRACT, encoding="utf-8")
    v2.write_text(REVISED_CONTRACT, encoding="utf-8")

    # High-severity findings present -> exit code 2
    assert main(["compare", str(v1), str(v2), "--format", "text", "--fail-on", "high"]) == 2
    # Identical documents -> exit code 0 even with --fail-on low
    assert main(["compare", str(v1), str(v1), "--format", "text", "--fail-on", "low"]) == 0
    _ = capsys.readouterr()  # type: ignore[attr-defined]


def test_cli_error_handling_for_missing_file_and_bad_threshold(
    tmp_path: Path, capsys: object
) -> None:
    v1 = tmp_path / "v1.md"
    v1.write_text(BASELINE_CONTRACT, encoding="utf-8")

    assert main(["compare", str(v1), str(tmp_path / "missing.md")]) == 1
    err1 = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "file not found" in err1

    assert main(["compare", str(v1), str(v1), "--threshold", "1.5"]) == 1
    err2 = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "--threshold" in err2


def test_cli_parse_and_rules_subcommands(tmp_path: Path, capsys: object) -> None:
    v1 = tmp_path / "v1.md"
    v1.write_text(BASELINE_CONTRACT, encoding="utf-8")

    assert main(["parse", str(v1), "--format", "json"]) == 0
    parse_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert parse_out["clause_count"] == 3

    assert main(["rules", "--format", "json"]) == 0
    rules_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert "modal_tiers" in rules_out
    assert "auto_renewal" in rules_out["liability_keyword_groups"]

    assert main(["rules", "--format", "text"]) == 0
    rules_txt = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "Modal Tiers:" in rules_txt
