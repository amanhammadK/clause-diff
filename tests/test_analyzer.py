"""Tests for modal shifts, numeric/cap edits, negations, and liability keywords."""

from __future__ import annotations

from clause_diff import compare_texts


def test_detects_modal_verb_weakening_and_strengthening() -> None:
    old_doc = """## 1. Security Incident Notice
Provider shall notify Customer of any security incident and must provide a root-cause report.
Customer may audit security controls annually.
"""
    new_doc = """## 1. Security Incident Notice
Provider may notify Customer of any security incident and should provide a root-cause report.
Customer shall audit security controls annually.
"""
    report = compare_texts(old_doc, new_doc)
    modal_findings = [f for _, f in report.all_findings if f.category == "modal_shift"]
    pairs = {(f.before.lower(), f.after.lower()) for f in modal_findings if f.before and f.after}
    assert ("shall", "may") in pairs
    assert ("must", "should") in pairs
    assert ("may", "shall") in pairs

    shall_to_may = next(f for f in modal_findings if f.before == "shall" and f.after == "may")
    assert shall_to_may.severity == "high"
    assert shall_to_may.detail["direction"] == "weakened"


def test_detects_qualified_efforts_modal_downgrade() -> None:
    old_doc = "## 1. Support\nVendor shall remediate critical defects within 24 hours.\n"
    new_doc = (
        "## 1. Support\n"
        "Vendor shall use commercially reasonable efforts to remediate critical defects "
        "within 24 hours.\n"
    )
    report = compare_texts(old_doc, new_doc)
    modal_findings = [f for _, f in report.all_findings if f.category == "modal_shift"]
    assert len(modal_findings) == 1
    assert modal_findings[0].severity == "high"
    assert modal_findings[0].detail["direction"] == "weakened"
    assert modal_findings[0].detail["new_tier"] == "qualified"


def test_detects_currency_duration_and_percentage_changes() -> None:
    old_doc = """## 1. SLA and Liability Cap
Provider guarantees 99.95% monthly uptime.
Customer must submit refund requests within 30 days.
Provider's total aggregate liability is capped at $10,000.
"""
    new_doc = """## 1. SLA and Liability Cap
Provider guarantees 99.5% monthly uptime.
Customer must submit refund requests within 90 days.
Provider's total aggregate liability is capped at $1,000.
"""
    report = compare_texts(old_doc, new_doc)
    numeric = [f for _, f in report.all_findings if f.category == "numeric_change"]
    assert len(numeric) == 3

    by_kind = {f.detail["kind"]: f for f in numeric}
    assert by_kind["percentage"].before == "99.95%"
    assert by_kind["percentage"].after == "99.5%"
    assert by_kind["percentage"].detail["direction"] == "decreased"
    assert by_kind["percentage"].severity == "high"

    assert by_kind["duration"].before == "30 days"
    assert by_kind["duration"].after == "90 days"
    assert by_kind["duration"].detail["direction"] == "increased"

    assert by_kind["currency"].before == "$10,000"
    assert by_kind["currency"].after == "$1,000"
    assert by_kind["currency"].detail["direction"] == "decreased"


def test_detects_spelled_out_legal_durations_and_scaled_currency() -> None:
    old_doc = "## 1. Notice\nNotice requires thirty (30) days and coverage of $2M.\n"
    new_doc = "## 1. Notice\nNotice requires ninety (90) days and coverage of $500k.\n"
    report = compare_texts(old_doc, new_doc)
    numeric = [f for _, f in report.all_findings if f.category == "numeric_change"]
    by_kind = {f.detail["kind"]: f for f in numeric}
    assert by_kind["duration"].detail["old_value"] == 30.0
    assert by_kind["duration"].detail["new_value"] == 90.0
    assert by_kind["currency"].detail["old_value"] == 2_000_000.0
    assert by_kind["currency"].detail["new_value"] == 500_000.0
    assert by_kind["currency"].detail["direction"] == "decreased"


def test_detects_negation_insertion_and_removal() -> None:
    old_doc = """## 1. Assignment and Liability
Provider is liable for third-party data losses.
Customer may assign this Agreement without prior written consent.
"""
    new_doc = """## 1. Assignment and Liability
Provider is not liable for third-party data losses.
Customer may assign this Agreement with prior written consent.
"""
    report = compare_texts(old_doc, new_doc)
    negations = [f for _, f in report.all_findings if f.category == "negation_change"]
    actions = {f.detail["action"] for f in negations}
    assert actions == {"inserted", "removed"}
    assert all(f.severity == "high" for f in negations)


def test_detects_auto_renewal_indemnification_and_termination_keywords() -> None:
    old_doc = """## 1. Term and Liability
This Agreement remains in effect for 12 months.
Provider shall defend and indemnify Customer against intellectual property claims.
Either party may terminate for cause upon material breach.
"""
    new_doc = """## 1. Term and Liability
This Agreement remains in effect for 12 months and will automatically renew for
successive terms unless opt-out notice is sent.
Provider makes no warranty and disclaims all warranties for the Services.
Provider may exercise termination for convenience without cause at its sole discretion.
"""
    report = compare_texts(old_doc, new_doc)
    kw_findings = [f for _, f in report.all_findings if f.category == "liability_keyword"]
    groups_actions = {(f.detail["group"], f.detail["action"]) for f in kw_findings}

    assert ("auto_renewal", "added") in groups_actions
    assert ("indemnification", "removed") in groups_actions
    assert ("termination", "added") in groups_actions
    assert ("liability_cap", "added") in groups_actions
    assert ("unilateral_and_ip", "added") in groups_actions


def test_added_high_risk_clause_flags_clause_and_keywords() -> None:
    old_doc = "## 1. Fees\nCustomer shall pay fees annually.\n"
    new_doc = (
        "## 1. Fees\nCustomer shall pay fees annually.\n\n"
        "## 2. Arbitration\n"
        "All disputes are subject to binding arbitration and a class action waiver.\n"
    )
    report = compare_texts(old_doc, new_doc)
    added_match = next(m for m in report.matches if m.status == "added")
    assert added_match.max_severity == "high"
    categories = {f.category for f in added_match.findings}
    assert "clause_added" in categories
    assert "liability_keyword" in categories


def test_identical_documents_have_zero_findings() -> None:
    doc = """## 1. Confidentiality
Each party shall keep Confidential Information secret for 3 years.

## 2. Payment
Customer must pay invoices within 30 days.
"""
    report = compare_texts(doc, doc)
    assert report.summary()["total_findings"] == 0
    assert report.summary()["unchanged"] == 2
    assert report.max_severity == "none"
