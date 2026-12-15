"""Tests for clause alignment across renumbering, reordering, additions, and removals."""

from __future__ import annotations

from clause_diff import compare_texts


def test_align_renumbered_clauses_after_insertion() -> None:
    old_doc = """## 1. Payment Terms
Customer shall pay all undisputed invoices within 30 days of receipt.

## 2. Confidentiality
Each party shall keep Confidential Information strictly confidential for 3 years.

## 3. Governing Law
This Agreement is governed by the laws of the State of New York.
"""
    new_doc = """## 1. Definitions
"Platform" means the hosted software services provided by Vendor.

## 2. Payment Terms
Customer shall pay all undisputed invoices within 30 days of receipt.

## 3. Confidentiality
Each party shall keep Confidential Information strictly confidential for 3 years.

## 4. Governing Law
This Agreement is governed by the laws of the State of New York.
"""
    report = compare_texts(old_doc, new_doc)
    summary = report.summary()
    assert summary["added"] == 1
    assert summary["removed"] == 0
    assert summary["unchanged"] == 3
    assert summary["renumbered"] == 3
    # Inserting clause 1 shifts numbering but preserves relative order of existing clauses
    assert summary["reordered"] == 0


def test_align_reordered_and_modified_clauses() -> None:
    old_doc = """## 1. Service Availability
Provider shall maintain 99.95% monthly uptime for all production services.

## 2. Limitation of Liability
Provider's aggregate liability shall not exceed $50,000.

## 3. Termination
Either party may terminate this Agreement upon 30 days written notice.
"""
    new_doc = """## 1. Termination
Either party may terminate this Agreement upon 90 days written notice.

## 2. Service Availability
Provider shall maintain 99.95% monthly uptime for all production services.

## 3. Limitation of Liability
Provider's aggregate liability shall not exceed $10,000.
"""
    report = compare_texts(old_doc, new_doc)
    summary = report.summary()
    assert summary["added"] == 0
    assert summary["removed"] == 0
    assert summary["modified"] == 2
    assert summary["unchanged"] == 1
    assert summary["renumbered"] == 3
    assert summary["reordered"] >= 1

    by_heading = {(m.new_clause.heading if m.new_clause else ""): m for m in report.matches}
    assert by_heading["Termination"].old_clause is not None
    assert by_heading["Termination"].old_clause.number == "3"
    assert by_heading["Termination"].new_clause is not None
    assert by_heading["Termination"].new_clause.number == "1"
    assert by_heading["Termination"].reordered is True


def test_align_detects_unrelated_added_and_removed_clauses() -> None:
    old_doc = """## 1. Escrow Deposit
Provider shall deposit source code with an accredited escrow agent quarterly.

## 2. Payment
Customer shall pay invoices within 30 days.
"""
    new_doc = """## 1. Payment
Customer shall pay invoices within 30 days.

## 2. Export Compliance
Customer agrees to comply with all United States export administration regulations.
"""
    report = compare_texts(old_doc, new_doc)
    statuses = [m.status for m in report.matches]
    assert "removed" in statuses
    assert "added" in statuses
    assert "unchanged" in statuses
    assert report.summary()["removed"] == 1
    assert report.summary()["added"] == 1


def test_align_handles_one_empty_document() -> None:
    doc = "## 1. Confidentiality\nEach party shall keep secrets confidential.\n"
    added_report = compare_texts("", doc)
    assert added_report.summary()["added"] == 1
    assert added_report.summary()["removed"] == 0

    removed_report = compare_texts(doc, "")
    assert removed_report.summary()["removed"] == 1
    assert removed_report.summary()["added"] == 0
