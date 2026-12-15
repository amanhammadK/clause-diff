"""Tests for Markdown and plain-text contract/policy clause parsing."""

from __future__ import annotations

from clause_diff.parser import normalize_clause_number, parse_document


def test_parse_markdown_numbered_headings() -> None:
    doc = """# Master Services Agreement

## 1. Definitions
"Confidential Information" means all non-public business data.

## 2.1 Payment Terms
Customer shall pay all undisputed invoices within 30 days.

## 2.2 Late Fees
Overdue balances accrue interest at 1.5% per month.
"""
    clauses = parse_document(doc)
    assert len(clauses) == 3
    assert clauses[0].number == "1"
    assert clauses[0].heading == "Definitions"
    assert clauses[1].number == "2.1"
    assert clauses[1].heading == "Payment Terms"
    assert "30 days" in clauses[1].body
    assert clauses[2].number == "2.2"
    assert clauses[2].heading == "Late Fees"


def test_parse_plain_text_sections_and_inline_titles() -> None:
    doc = """ARTICLE I - SCOPE
Provider shall deliver the hosted software platform described in Schedule A.

Section 2.1: Confidentiality. Each party shall protect Confidential Information
using reasonable care.

3.1 Limitation of Liability. Neither party shall be liable for indirect damages.
"""
    clauses = parse_document(doc)
    assert len(clauses) == 3
    assert clauses[0].number == "ARTICLE I"
    assert clauses[0].heading == "SCOPE"
    assert clauses[1].number == "Section 2.1"
    assert clauses[1].heading == "Confidentiality"
    assert clauses[1].body.startswith("Each party shall protect")
    assert clauses[2].number == "3.1"
    assert clauses[2].heading == "Limitation of Liability"


def test_parse_plain_text_inline_numbered_body_without_title() -> None:
    doc = """1.1 Provider shall maintain 99.9% monthly uptime for the production API.
1.2 Customer must notify Provider within 15 days of any billing dispute.
"""
    clauses = parse_document(doc)
    assert len(clauses) == 2
    assert clauses[0].number == "1.1"
    assert clauses[0].heading == ""
    assert "99.9% monthly uptime" in clauses[0].body
    assert clauses[1].number == "1.2"
    assert "15 days" in clauses[1].body


def test_parse_all_caps_headings_and_preamble() -> None:
    doc = """This Terms of Service governs your access to the platform.

GOVERNING LAW
This Agreement is governed by the laws of Delaware.

TERM AND TERMINATION
Either party may terminate on 30 days written notice.
"""
    clauses = parse_document(doc)
    assert len(clauses) == 3
    assert clauses[0].number == "Preamble"
    assert "governs your access" in clauses[0].body
    assert clauses[1].heading == "Governing Law"
    assert clauses[2].heading == "Term And Termination"


def test_parse_ignores_code_fences_and_falls_back_to_paragraphs() -> None:
    md_with_fence = """## 1. API Usage
Call the endpoint using the sample below:

```bash
# Not a legal heading
curl https://api.example.com
```
"""
    clauses = parse_document(md_with_fence)
    assert len(clauses) == 1
    assert "# Not a legal heading" in clauses[0].body

    plain_unnumbered = "First policy paragraph.\n\nSecond policy paragraph."
    fallback = parse_document(plain_unnumbered)
    assert len(fallback) == 2
    assert [c.id for c in fallback] == ["P1", "P2"]


def test_parse_empty_and_whitespace_documents() -> None:
    assert parse_document("") == []
    assert parse_document("   \n\t\n  ") == []


def test_normalize_clause_number() -> None:
    assert normalize_clause_number("Section 2.1.") == "2.1"
    assert normalize_clause_number("ARTICLE IV") == "iv"
    assert normalize_clause_number("Clause 3.2.1)") == "3.2.1"
