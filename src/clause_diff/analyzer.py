"""Semantic legal/policy diff analyzer for aligned clauses."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from clause_diff.aligner import align_clauses, normalize_text
from clause_diff.models import Clause, ClauseMatch, DiffReport, Finding, Severity

_DIFF_TOKEN_RE = re.compile(
    r"\s+|"
    r"[$€£¥]\d[\d,]*(?:\.\d+)?(?:\s*[kKmMbB]\b)?|"
    r"\d[\d,]*(?:\.\d+)?%|"
    r"\d[\d,]*(?:\.\d+)?|"
    r"[A-Za-z]+(?:[-'][A-Za-z]+)*|"
    r"[^\s]"
)

# Modal expressions ordered longest-first to avoid partial shadows
MODAL_TIERS: dict[str, tuple[str, int, int]] = {
    # phrase: (tier_name, polarity [+1/-1], strength_rank)
    "shall use commercially reasonable efforts to": ("qualified", 1, 2),
    "will use commercially reasonable efforts to": ("qualified", 1, 2),
    "shall use reasonable efforts to": ("qualified", 1, 2),
    "will use reasonable efforts to": ("qualified", 1, 2),
    "commercially reasonable efforts": ("qualified", 1, 2),
    "reasonable efforts": ("qualified", 1, 2),
    "best efforts": ("qualified", 1, 2),
    "reserves the right to": ("permissive", 1, 1),
    "reserve the right to": ("permissive", 1, 1),
    "at its sole discretion": ("permissive", 1, 1),
    "in its sole discretion": ("permissive", 1, 1),
    "at its discretion": ("permissive", 1, 1),
    "is prohibited from": ("prohibition", -1, -3),
    "are prohibited from": ("prohibition", -1, -3),
    "is obligated to": ("mandatory", 1, 3),
    "are obligated to": ("mandatory", 1, 3),
    "is required to": ("mandatory", 1, 3),
    "are required to": ("mandatory", 1, 3),
    "undertakes to": ("mandatory", 1, 3),
    "agrees not to": ("prohibition", -1, -3),
    "agree not to": ("prohibition", -1, -3),
    "agrees to": ("mandatory", 1, 3),
    "agree to": ("mandatory", 1, 3),
    "endeavors to": ("qualified", 1, 2),
    "endeavor to": ("qualified", 1, 2),
    "shall not": ("prohibition", -1, -3),
    "must not": ("prohibition", -1, -3),
    "may not": ("prohibition", -1, -3),
    "will not": ("prohibition", -1, -3),
    "ought to": ("qualified", 1, 2),
    "cannot": ("prohibition", -1, -3),
    "can't": ("prohibition", -1, -3),
    "won't": ("prohibition", -1, -3),
    "shall": ("mandatory", 1, 3),
    "must": ("mandatory", 1, 3),
    "will": ("mandatory", 1, 3),
    "should": ("qualified", 1, 2),
    "may": ("permissive", 1, 1),
    "might": ("permissive", 1, 1),
    "could": ("permissive", 1, 1),
    "can": ("permissive", 1, 1),
}

_SORTED_MODALS = sorted(MODAL_TIERS.keys(), key=len, reverse=True)
_MODAL_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(m) for m in _SORTED_MODALS) + r")\b",
    re.IGNORECASE,
)

NEGATION_TERMS: tuple[str, ...] = (
    "under no circumstances",
    "in no event",
    "other than",
    "except as",
    "shall not",
    "must not",
    "may not",
    "will not",
    "does not",
    "do not",
    "did not",
    "is not",
    "are not",
    "was not",
    "were not",
    "has not",
    "have not",
    "notwithstanding",
    "excluding",
    "without",
    "neither",
    "nothing",
    "nowhere",
    "cannot",
    "unless",
    "except",
    "exempt",
    "never",
    "none",
    "can't",
    "won't",
    "don't",
    "doesn't",
    "didn't",
    "isn't",
    "aren't",
    "not",
    "nor",
    "no",
)

_NEGATION_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(term) for term in NEGATION_TERMS) + r")\b",
    re.IGNORECASE,
)

LIABILITY_KEYWORD_GROUPS: dict[str, dict[str, Any]] = {
    "auto_renewal": {
        "severity": "high",
        "terms": (
            "automatic renewal",
            "automatically renews",
            "automatically renew",
            "auto-renewal",
            "auto-renew",
            "successive terms",
            "non-renewal",
            "evergreen",
            "opt-out",
        ),
    },
    "indemnification": {
        "severity": "high",
        "terms": (
            "defend and indemnify",
            "third-party claims",
            "indemnification",
            "hold harmless",
            "duty to defend",
            "indemnifies",
            "indemnified",
            "indemnify",
        ),
    },
    "termination": {
        "severity": "high",
        "terms": (
            "termination for convenience",
            "terminate for convenience",
            "immediate termination",
            "without cause",
            "cure period",
            "termination",
            "suspension",
            "cancellation",
            "for cause",
            "terminate",
            "suspend",
        ),
    },
    "liability_cap": {
        "severity": "high",
        "terms": (
            "limitation of liability",
            "disclaims all warranties",
            "consequential damages",
            "incidental damages",
            "indirect damages",
            "punitive damages",
            "special damages",
            "warranty disclaimer",
            "unlimited liability",
            "aggregate liability",
            "willful misconduct",
            "gross negligence",
            "lost profits",
            "no warranty",
            "as-is",
            "as is",
        ),
    },
    "dispute_and_governance": {
        "severity": "high",
        "terms": (
            "exclusive jurisdiction",
            "class action waiver",
            "binding arbitration",
            "injunctive relief",
            "governing law",
            "class action",
            "arbitration",
            "jury trial",
            "waive jury",
        ),
    },
    "unilateral_and_ip": {
        "severity": "high",
        "terms": (
            "modify at any time",
            "change at any time",
            "work made for hire",
            "sole discretion",
            "without notice",
            "non-refundable",
            "sublicensable",
            "irrevocable",
            "unilateral",
            "assignment",
            "perpetual",
        ),
    },
    "data_and_sla": {
        "severity": "medium",
        "terms": (
            "service credits",
            "service credit",
            "subprocessors",
            "personal data",
            "subprocessor",
            "audit rights",
            "availability",
            "data breach",
            "uptime",
        ),
    },
}

_NUMBER_WORDS: dict[str, float] = {
    "zero": 0.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "eleven": 11.0,
    "twelve": 12.0,
    "fifteen": 15.0,
    "twenty": 20.0,
    "thirty": 30.0,
    "forty-five": 45.0,
    "forty": 40.0,
    "fifty": 50.0,
    "sixty": 60.0,
    "ninety": 90.0,
    "hundred": 100.0,
    "one hundred": 100.0,
}

_DURATION_UNIT_DAYS: dict[str, float] = {
    "minute": 1.0 / 1440.0,
    "minutes": 1.0 / 1440.0,
    "min": 1.0 / 1440.0,
    "hour": 1.0 / 24.0,
    "hours": 1.0 / 24.0,
    "hr": 1.0 / 24.0,
    "hrs": 1.0 / 24.0,
    "day": 1.0,
    "days": 1.0,
    "calendar day": 1.0,
    "calendar days": 1.0,
    "business day": 1.0,
    "business days": 1.0,
    "working day": 1.0,
    "working days": 1.0,
    "week": 7.0,
    "weeks": 7.0,
    "month": 30.0,
    "months": 30.0,
    "year": 365.0,
    "years": 365.0,
}

_CURRENCY_SYMBOL_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "usd": "USD",
    "eur": "EUR",
    "gbp": "GBP",
    "cad": "CAD",
    "aud": "AUD",
    "dollars": "USD",
    "dollar": "USD",
    "euros": "EUR",
    "euro": "EUR",
    "pounds": "GBP",
    "pound": "GBP",
}

_SCALE_MAP = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
}

# Structured quantity regexes
_CURRENCY_RE = re.compile(
    r"(?:(?P<sym>[$€£¥])\s*(?P<amt1>\d[\d,]*(?:\.\d+)?)\s*(?P<scale1>thousand|million|billion|[kKmMbB]\b)?)"
    r"|(?:(?P<code1>USD|EUR|GBP|CAD|AUD)\s+(?P<amt2>\d[\d,]*(?:\.\d+)?)\s*(?P<scale2>thousand|million|billion|[kKmMbB]\b)?)"
    r"|(?:(?P<amt3>\d[\d,]*(?:\.\d+)?)\s*(?P<scale3>thousand|million|billion)?\s+(?P<code2>dollars?|euros?|pounds?|USD|EUR|GBP)\b)",
    re.IGNORECASE,
)

_PERCENT_RE = re.compile(
    r"(?P<val>\d[\d,]*(?:\.\d+)?)\s*(?:%|(?:\s*(?:percent|per\s+cent)\b))",
    re.IGNORECASE,
)

_WORD_NUM_ALT = "|".join(re.escape(w) for w in sorted(_NUMBER_WORDS, key=len, reverse=True))
_DURATION_UNITS_ALT = (
    r"(?:calendar\s+days?|business\s+days?|working\s+days?|"
    r"days?|weeks?|months?|years?|hours?|hrs?|minutes?|min)"
)
_DURATION_RE = re.compile(
    r"\b(?:(?P<word>"
    + _WORD_NUM_ALT
    + r")\s*\(\s*(?P<paren_num>\d[\d,]*(?:\.\d+)?)\s*\)"
    + r"|(?P<num>\d[\d,]*(?:\.\d+)?)"
    + r"|(?P<word_only>"
    + _WORD_NUM_ALT
    + r"))\s+(?P<unit>"
    + _DURATION_UNITS_ALT
    + r")\b",
    re.IGNORECASE,
)

_MULTIPLIER_RE = re.compile(
    r"\b(?P<num>\d+(?:\.\d+)?)\s*[xX]\b|\b(?P<word>" + _WORD_NUM_ALT + r")\s+times\b",
    re.IGNORECASE,
)

_PLAIN_NUM_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")


@dataclass(frozen=True)
class Quantity:
    """A parsed numeric, monetary, percentage, or duration expression."""

    kind: str
    raw: str
    value: float
    unit: str
    comparable_value: float
    start: int
    end: int


def tokenize_diff(text: str) -> list[str]:
    """Tokenize text while preserving whitespace and punctuation for clean diffs."""
    return _DIFF_TOKEN_RE.findall(text)


def compute_word_diff(old_text: str, new_text: str) -> list[tuple[str, str]]:
    """Compute a clean token-level diff as coalesced (op, text) chunks."""
    old_tokens = tokenize_diff(old_text)
    new_tokens = tokenize_diff(new_text)
    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    chunks: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            text = "".join(old_tokens[i1:i2])
            if text:
                chunks.append(("equal", text))
        elif tag == "delete":
            text = "".join(old_tokens[i1:i2])
            if text:
                chunks.append(("delete", text))
        elif tag == "insert":
            text = "".join(new_tokens[j1:j2])
            if text:
                chunks.append(("insert", text))
        elif tag == "replace":
            del_text = "".join(old_tokens[i1:i2])
            ins_text = "".join(new_tokens[j1:j2])
            if del_text:
                chunks.append(("delete", del_text))
            if ins_text:
                chunks.append(("insert", ins_text))
    return chunks


def _token_char_offsets(tokens: list[str]) -> list[tuple[int, int]]:
    offsets: list[tuple[int, int]] = []
    pos = 0
    for tok in tokens:
        end = pos + len(tok)
        offsets.append((pos, end))
        pos = end
    return offsets


@dataclass(frozen=True)
class _DiffHunk:
    old_start: int
    old_end: int
    new_start: int
    new_end: int
    old_slice: str
    new_slice: str


def _extract_diff_hunks(old_text: str, new_text: str) -> list[_DiffHunk]:
    """Compute merged change hunks with exact character offsets in old and new text."""
    old_tokens = tokenize_diff(old_text)
    new_tokens = tokenize_diff(new_text)
    old_offs = _token_char_offsets(old_tokens)
    new_offs = _token_char_offsets(new_tokens)

    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    opcodes = matcher.get_opcodes()

    raw_hunks: list[tuple[int, int, int, int]] = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            continue
        o_start = old_offs[i1][0] if i1 < len(old_offs) else len(old_text)
        o_end = old_offs[i2 - 1][1] if i2 > i1 else o_start
        n_start = new_offs[j1][0] if j1 < len(new_offs) else len(new_text)
        n_end = new_offs[j2 - 1][1] if j2 > j1 else n_start
        raw_hunks.append((o_start, o_end, n_start, n_end))

    if not raw_hunks:
        return []

    # Merge nearby hunks separated by a tiny gap (<= 16 chars, no sentence break)
    merged: list[list[int]] = [list(raw_hunks[0])]
    for o_s, o_e, n_s, n_e in raw_hunks[1:]:
        prev = merged[-1]
        old_gap = old_text[prev[1] : o_s]
        new_gap = new_text[prev[3] : n_s]
        if (
            len(old_gap) <= 16
            and len(new_gap) <= 16
            and "." not in old_gap
            and "." not in new_gap
            and "\n" not in old_gap
            and "\n" not in new_gap
        ):
            prev[1] = o_e
            prev[3] = n_e
        else:
            merged.append([o_s, o_e, n_s, n_e])

    return [
        _DiffHunk(
            old_start=h[0],
            old_end=h[1],
            new_start=h[2],
            new_end=h[3],
            old_slice=old_text[h[0] : h[1]],
            new_slice=new_text[h[2] : h[3]],
        )
        for h in merged
    ]


def _sentence_window(text: str, start: int, end: int, pad: int = 45) -> tuple[int, int, str]:
    """Return a concise sentence-bounded window around [start, end]."""
    left = max(0, start - pad)
    right = min(len(text), end + pad)

    # Snap left to sentence/line boundary if inside window
    for boundary in ("\n", ".", ";"):
        b_idx = text.rfind(boundary, left, start)
        if b_idx != -1:
            left = b_idx + 1
            break
    else:
        while left > 0 and not text[left - 1].isspace():
            left -= 1

    for boundary in ("\n", ".", ";"):
        b_idx = text.find(boundary, end, right)
        if b_idx != -1:
            right = b_idx + 1
            break
    else:
        while right < len(text) and not text[right].isspace():
            right += 1

    snippet = re.sub(r"\s+", " ", text[left:right]).strip()
    return left, right, snippet


def _spans_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    if b_start == b_end:
        return a_start <= b_start <= a_end
    return a_start < b_end and b_start < a_end


def _detect_modal_shifts(old_text: str, new_text: str, hunks: list[_DiffHunk]) -> list[Finding]:
    """Detect obligation/modal verb shifts across aligned diff hunks."""
    findings: list[Finding] = []
    seen_keys: set[tuple[str, str, int]] = set()

    old_modals = [
        (m.start(), m.end(), m.group(0), m.group(0).lower()) for m in _MODAL_RE.finditer(old_text)
    ]
    new_modals = [
        (m.start(), m.end(), m.group(0), m.group(0).lower()) for m in _MODAL_RE.finditer(new_text)
    ]

    for hunk_idx, hunk in enumerate(hunks):
        # Expand hunk bounds slightly to catch phrase extensions like "shall" -> "shall not"
        o_lo = max(0, hunk.old_start - 12)
        o_hi = min(len(old_text), hunk.old_end + 12)
        n_lo = max(0, hunk.new_start - 12)
        n_hi = min(len(new_text), hunk.new_end + 12)

        o_hits = [m for m in old_modals if _spans_overlap(m[0], m[1], o_lo, o_hi)]
        n_hits = [m for m in new_modals if _spans_overlap(m[0], m[1], n_lo, n_hi)]

        # Filter to modals that actually intersect the changed region OR whose partner changed
        o_changed = [m for m in o_hits if _spans_overlap(m[0], m[1], hunk.old_start, hunk.old_end)]
        n_changed = [m for m in n_hits if _spans_overlap(m[0], m[1], hunk.new_start, hunk.new_end)]

        # Handle pure insertion/deletion directly adjacent to a modal
        # (e.g., "shall" -> "shall not" or "shall" -> "shall use reasonable efforts to")
        if not o_changed and n_changed and o_hits:
            o_changed = [
                m
                for m in o_hits
                if abs(m[1] - hunk.old_start) <= 2 or abs(m[0] - hunk.old_end) <= 2
            ]
        if not n_changed and o_changed and n_hits:
            n_changed = [
                m
                for m in n_hits
                if abs(m[1] - hunk.new_start) <= 2 or abs(m[0] - hunk.new_end) <= 2
            ]

        if not o_changed or not n_changed:
            continue

        # Cancel out identical normalized modals that remained untouched in the expanded window
        o_remaining = list(o_changed)
        n_remaining = list(n_changed)
        for om in list(o_remaining):
            for nm in list(n_remaining):
                if om[3] == nm[3]:
                    o_remaining.remove(om)
                    n_remaining.remove(nm)
                    break

        for om, nm in zip(o_remaining, n_remaining, strict=False):
            old_norm = om[3]
            new_norm = nm[3]
            old_tier, old_pol, old_rank = MODAL_TIERS[old_norm]
            new_tier, new_pol, new_rank = MODAL_TIERS[new_norm]
            if old_tier == new_tier and old_pol == new_pol:
                continue

            key = (old_norm, new_norm, hunk_idx)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            if old_pol != new_pol:
                direction = "flipped"
                severity: Severity = "high"
                summary = (
                    f"Obligation polarity flipped: '{om[2]}' ({old_tier}) -> '{nm[2]}' ({new_tier})"
                )
            elif new_rank < old_rank:
                direction = "weakened"
                severity = "high" if old_tier == "mandatory" else "medium"
                summary = f"Obligation weakened: '{om[2]}' ({old_tier}) -> '{nm[2]}' ({new_tier})"
            else:
                direction = "strengthened"
                severity = (
                    "high" if new_tier == "mandatory" and old_tier == "permissive" else "medium"
                )
                summary = (
                    f"Obligation strengthened: '{om[2]}' ({old_tier}) -> '{nm[2]}' ({new_tier})"
                )

            _, _, before_ctx = _sentence_window(old_text, om[0], om[1])
            _, _, after_ctx = _sentence_window(new_text, nm[0], nm[1])
            findings.append(
                Finding(
                    category="modal_shift",
                    severity=severity,
                    summary=summary,
                    before=om[2],
                    after=nm[2],
                    detail={
                        "direction": direction,
                        "old_tier": old_tier,
                        "new_tier": new_tier,
                        "before_context": before_ctx,
                        "after_context": after_ctx,
                    },
                )
            )

    return findings


def _parse_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def extract_quantities(text: str) -> list[Quantity]:
    """Extract currency, percentage, duration, and multiplier quantities from text."""
    found: list[Quantity] = []
    occupied: list[tuple[int, int]] = []

    def is_free(start: int, end: int) -> bool:
        return not any(_spans_overlap(start, end, s, e) for s, e in occupied)

    # 1. Currency
    for m in _CURRENCY_RE.finditer(text):
        start, end = m.span()
        if not is_free(start, end):
            continue
        if m.group("amt1"):
            val = _parse_float(m.group("amt1"))
            scale = (m.group("scale1") or "").lower()
            unit = _CURRENCY_SYMBOL_MAP.get(m.group("sym"), m.group("sym"))
        elif m.group("amt2"):
            val = _parse_float(m.group("amt2"))
            scale = (m.group("scale2") or "").lower()
            unit = _CURRENCY_SYMBOL_MAP.get(m.group("code1").lower(), m.group("code1").upper())
        else:
            val = _parse_float(m.group("amt3"))
            scale = (m.group("scale3") or "").lower()
            unit = _CURRENCY_SYMBOL_MAP.get(m.group("code2").lower(), m.group("code2").upper())
        scaled_val = val * _SCALE_MAP.get(scale, 1.0)
        found.append(
            Quantity(
                kind="currency",
                raw=m.group(0).strip(),
                value=scaled_val,
                unit=unit,
                comparable_value=scaled_val,
                start=start,
                end=end,
            )
        )
        occupied.append((start, end))

    # 2. Percentages
    for m in _PERCENT_RE.finditer(text):
        start, end = m.span()
        if not is_free(start, end):
            continue
        val = _parse_float(m.group("val"))
        found.append(
            Quantity(
                kind="percentage",
                raw=m.group(0).strip(),
                value=val,
                unit="%",
                comparable_value=val,
                start=start,
                end=end,
            )
        )
        occupied.append((start, end))

    # 3. Durations
    for m in _DURATION_RE.finditer(text):
        start, end = m.span()
        if not is_free(start, end):
            continue
        if m.group("paren_num"):
            val = _parse_float(m.group("paren_num"))
        elif m.group("num"):
            val = _parse_float(m.group("num"))
        else:
            val = _NUMBER_WORDS.get(m.group("word_only").lower(), 0.0)
        unit_norm = re.sub(r"\s+", " ", m.group("unit").strip().lower())
        days_mult = _DURATION_UNIT_DAYS.get(unit_norm, 1.0)
        found.append(
            Quantity(
                kind="duration",
                raw=m.group(0).strip(),
                value=val,
                unit=unit_norm,
                comparable_value=val * days_mult,
                start=start,
                end=end,
            )
        )
        occupied.append((start, end))

    # 4. Multipliers (e.g., "3x", "two times")
    for m in _MULTIPLIER_RE.finditer(text):
        start, end = m.span()
        if not is_free(start, end):
            continue
        if m.group("num"):
            val = _parse_float(m.group("num"))
        else:
            val = _NUMBER_WORDS.get(m.group("word").lower(), 0.0)
        found.append(
            Quantity(
                kind="multiplier",
                raw=m.group(0).strip(),
                value=val,
                unit="x",
                comparable_value=val,
                start=start,
                end=end,
            )
        )
        occupied.append((start, end))

    found.sort(key=lambda q: q.start)
    return found


def _quantity_direction(old_q: Quantity, new_q: Quantity) -> str:
    if old_q.kind != new_q.kind:
        return "changed"
    if old_q.kind == "currency" and old_q.unit != new_q.unit:
        return "currency_changed"
    if new_q.comparable_value > old_q.comparable_value:
        return "increased"
    if new_q.comparable_value < old_q.comparable_value:
        return "decreased"
    if old_q.unit != new_q.unit:
        return "unit_changed"
    return "unchanged"


def _detect_numeric_changes(old_text: str, new_text: str, hunks: list[_DiffHunk]) -> list[Finding]:
    """Detect monetary, percentage, duration, multiplier, and numeric edits."""
    findings: list[Finding] = []
    old_quantities = extract_quantities(old_text)
    new_quantities = extract_quantities(new_text)
    used_old_q: set[int] = set()
    used_new_q: set[int] = set()

    for hunk in hunks:
        o_hits = [
            (idx, q)
            for idx, q in enumerate(old_quantities)
            if idx not in used_old_q
            and _spans_overlap(q.start, q.end, hunk.old_start, hunk.old_end)
        ]
        n_hits = [
            (idx, q)
            for idx, q in enumerate(new_quantities)
            if idx not in used_new_q
            and _spans_overlap(q.start, q.end, hunk.new_start, hunk.new_end)
        ]

        # Match same-kind quantities first
        matched_o: set[int] = set()
        matched_n: set[int] = set()
        pairs: list[tuple[Quantity, Quantity]] = []

        for oi, oq in o_hits:
            for ni, nq in n_hits:
                if ni in matched_n:
                    continue
                if oq.kind == nq.kind:
                    pairs.append((oq, nq))
                    matched_o.add(oi)
                    matched_n.add(ni)
                    used_old_q.add(oi)
                    used_new_q.add(ni)
                    break

        # Positional fallback for remaining structured quantities in the same hunk
        rem_o = [(oi, oq) for oi, oq in o_hits if oi not in matched_o]
        rem_n = [(ni, nq) for ni, nq in n_hits if ni not in matched_n]
        for (oi, oq), (ni, nq) in zip(rem_o, rem_n, strict=False):
            pairs.append((oq, nq))
            matched_o.add(oi)
            matched_n.add(ni)
            used_old_q.add(oi)
            used_new_q.add(ni)

        for oq, nq in pairs:
            direction = _quantity_direction(oq, nq)
            if direction == "unchanged" and oq.raw.lower() == nq.raw.lower():
                continue
            if direction == "unchanged":
                continue
            _, _, before_ctx = _sentence_window(old_text, oq.start, oq.end)
            _, _, after_ctx = _sentence_window(new_text, nq.start, nq.end)
            findings.append(
                Finding(
                    category="numeric_change",
                    severity="high",
                    summary=f"{oq.kind.capitalize()} {direction}: {oq.raw} -> {nq.raw}",
                    before=oq.raw,
                    after=nq.raw,
                    detail={
                        "kind": oq.kind,
                        "direction": direction,
                        "old_value": oq.value,
                        "new_value": nq.value,
                        "old_unit": oq.unit,
                        "new_unit": nq.unit,
                        "before_context": before_ctx,
                        "after_context": after_ctx,
                    },
                )
            )

        # Unpaired newly introduced or removed high-impact quantities (e.g. cap inserted/removed)
        for oi, oq in o_hits:
            if oi not in matched_o:
                used_old_q.add(oi)
                _, _, before_ctx = _sentence_window(old_text, oq.start, oq.end)
                findings.append(
                    Finding(
                        category="numeric_change",
                        severity="high",
                        summary=f"{oq.kind.capitalize()} removed: {oq.raw}",
                        before=oq.raw,
                        after=None,
                        detail={
                            "kind": oq.kind,
                            "direction": "removed",
                            "old_value": oq.value,
                            "old_unit": oq.unit,
                            "before_context": before_ctx,
                        },
                    )
                )
        for ni, nq in n_hits:
            if ni not in matched_n:
                used_new_q.add(ni)
                _, _, after_ctx = _sentence_window(new_text, nq.start, nq.end)
                findings.append(
                    Finding(
                        category="numeric_change",
                        severity="high",
                        summary=f"{nq.kind.capitalize()} added: {nq.raw}",
                        before=None,
                        after=nq.raw,
                        detail={
                            "kind": nq.kind,
                            "direction": "added",
                            "new_value": nq.value,
                            "new_unit": nq.unit,
                            "after_context": after_ctx,
                        },
                    )
                )

        # Plain standalone numbers inside changed hunk not covered by structured quantities
        if not o_hits and not n_hits:
            old_plain = _PLAIN_NUM_RE.findall(hunk.old_slice)
            new_plain = _PLAIN_NUM_RE.findall(hunk.new_slice)
            for op, np_val in zip(old_plain, new_plain, strict=False):
                if op != np_val:
                    o_val = _parse_float(op)
                    n_val = _parse_float(np_val)
                    direction = "increased" if n_val > o_val else "decreased"
                    findings.append(
                        Finding(
                            category="numeric_change",
                            severity="medium",
                            summary=f"Numeric value {direction}: {op} -> {np_val}",
                            before=op,
                            after=np_val,
                            detail={
                                "kind": "number",
                                "direction": direction,
                                "old_value": o_val,
                                "new_value": n_val,
                            },
                        )
                    )

    return findings


def _detect_negation_changes(old_text: str, new_text: str, hunks: list[_DiffHunk]) -> list[Finding]:
    """Detect negation insertions and removals in diff hunks."""
    findings: list[Finding] = []
    for hunk in hunks:
        old_negs = [m.group(0) for m in _NEGATION_RE.finditer(hunk.old_slice)]
        new_negs = [m.group(0) for m in _NEGATION_RE.finditer(hunk.new_slice)]
        if len(old_negs) == len(new_negs):
            continue

        _, _, before_ctx = _sentence_window(old_text, hunk.old_start, hunk.old_end)
        _, _, after_ctx = _sentence_window(new_text, hunk.new_start, hunk.new_end)

        if len(new_negs) > len(old_negs):
            added_terms = new_negs[len(old_negs) :]
            joined = ", ".join(f"'{t}'" for t in added_terms)
            findings.append(
                Finding(
                    category="negation_change",
                    severity="high",
                    summary=f"Negation inserted: {joined}",
                    before=before_ctx,
                    after=after_ctx,
                    detail={
                        "action": "inserted",
                        "terms": added_terms,
                    },
                )
            )
        else:
            removed_terms = old_negs[len(new_negs) :]
            joined = ", ".join(f"'{t}'" for t in removed_terms)
            findings.append(
                Finding(
                    category="negation_change",
                    severity="high",
                    summary=f"Negation removed: {joined}",
                    before=before_ctx,
                    after=after_ctx,
                    detail={
                        "action": "removed",
                        "terms": removed_terms,
                    },
                )
            )
    return findings


def _count_group_keywords(text: str) -> dict[tuple[str, str], int]:
    """Count non-overlapping keyword matches per (group, canonical_term)."""
    counts: dict[tuple[str, str], int] = {}
    for group, config in LIABILITY_KEYWORD_GROUPS.items():
        terms: tuple[str, ...] = config["terms"]
        pattern = re.compile(
            r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b",
            re.IGNORECASE,
        )
        for match in pattern.finditer(text):
            term = re.sub(r"\s+", " ", match.group(0).lower())
            counts[(group, term)] = counts.get((group, term), 0) + 1
    return counts


def _detect_liability_keyword_changes(old_text: str, new_text: str) -> list[Finding]:
    """Detect added or removed legal risk keywords (auto-renewal, indemnity, termination, etc.)."""
    old_counts = _count_group_keywords(old_text)
    new_counts = _count_group_keywords(new_text)
    all_keys = sorted(set(old_counts) | set(new_counts))

    findings: list[Finding] = []
    for group, term in all_keys:
        old_c = old_counts.get((group, term), 0)
        new_c = new_counts.get((group, term), 0)
        if old_c == new_c:
            continue

        base_sev: Severity = LIABILITY_KEYWORD_GROUPS[group]["severity"]
        if term == "data breach":
            base_sev = "high"

        if new_c > old_c:
            action = "added"
            summary = f"Risk keyword added ({group}): '{term}' ({old_c} -> {new_c})"
            before_val = None if old_c == 0 else f"{term} (x{old_c})"
            after_val = f"{term} (x{new_c})"
        else:
            action = "removed"
            summary = f"Risk keyword removed ({group}): '{term}' ({old_c} -> {new_c})"
            before_val = f"{term} (x{old_c})"
            after_val = None if new_c == 0 else f"{term} (x{new_c})"

        findings.append(
            Finding(
                category="liability_keyword",
                severity=base_sev,
                summary=summary,
                before=before_val,
                after=after_val,
                detail={
                    "group": group,
                    "keyword": term,
                    "action": action,
                    "old_count": old_c,
                    "new_count": new_c,
                },
            )
        )
    return findings


def _analyze_orphan_clause(clause: Clause, action: str) -> list[Finding]:
    """Analyze a newly added or entirely removed clause for high-impact terms."""
    text = clause.full_text
    kw_counts = _count_group_keywords(text)
    quantities = extract_quantities(text)

    has_high_kw = any(
        LIABILITY_KEYWORD_GROUPS[group]["severity"] == "high" or term == "data breach"
        for group, term in kw_counts
    )
    has_cap = any(q.kind in {"currency", "percentage", "duration"} for q in quantities)

    severity: Severity = "high" if (has_high_kw or has_cap) else "medium"
    category = "clause_added" if action == "added" else "clause_removed"
    verb = "Added" if action == "added" else "Removed"
    findings: list[Finding] = [
        Finding(
            category=category,
            severity=severity,
            summary=f"{verb} clause: {clause.label}",
            before=clause.label if action == "removed" else None,
            after=clause.label if action == "added" else None,
            detail={
                "keyword_groups": sorted({group for group, _ in kw_counts}),
                "quantities": [q.raw for q in quantities],
            },
        )
    ]

    for (group, term), count in sorted(kw_counts.items()):
        base_sev: Severity = LIABILITY_KEYWORD_GROUPS[group]["severity"]
        if term == "data breach":
            base_sev = "high"
        findings.append(
            Finding(
                category="liability_keyword",
                severity=base_sev,
                summary=f"Risk keyword {action} with clause ({group}): '{term}' (x{count})",
                before=f"{term} (x{count})" if action == "removed" else None,
                after=f"{term} (x{count})" if action == "added" else None,
                detail={
                    "group": group,
                    "keyword": term,
                    "action": action,
                    "old_count": count if action == "removed" else 0,
                    "new_count": count if action == "added" else 0,
                },
            )
        )

    return findings


def analyze_clause_pair(
    old_clause: Clause | None,
    new_clause: Clause | None,
    *,
    similarity: float,
    renumbered: bool,
    reordered: bool,
) -> ClauseMatch:
    """Analyze one aligned pair (or added/removed clause) and return a ClauseMatch."""
    if old_clause is None and new_clause is not None:
        return ClauseMatch(
            status="added",
            old_clause=None,
            new_clause=new_clause,
            similarity=0.0,
            findings=_analyze_orphan_clause(new_clause, "added"),
            word_diff=[("insert", new_clause.full_text)],
        )

    if new_clause is None and old_clause is not None:
        return ClauseMatch(
            status="removed",
            old_clause=old_clause,
            new_clause=None,
            similarity=0.0,
            findings=_analyze_orphan_clause(old_clause, "removed"),
            word_diff=[("delete", old_clause.full_text)],
        )

    assert old_clause is not None and new_clause is not None
    old_text = old_clause.full_text
    new_text = new_clause.full_text

    if normalize_text(old_text) == normalize_text(new_text):
        return ClauseMatch(
            status="unchanged",
            old_clause=old_clause,
            new_clause=new_clause,
            similarity=1.0,
            renumbered=renumbered,
            reordered=reordered,
            findings=[],
            word_diff=[("equal", new_text)],
        )

    word_diff = compute_word_diff(old_text, new_text)
    hunks = _extract_diff_hunks(old_text, new_text)

    findings: list[Finding] = []
    findings.extend(_detect_modal_shifts(old_text, new_text, hunks))
    findings.extend(_detect_numeric_changes(old_text, new_text, hunks))
    findings.extend(_detect_negation_changes(old_text, new_text, hunks))
    findings.extend(_detect_liability_keyword_changes(old_text, new_text))

    return ClauseMatch(
        status="modified",
        old_clause=old_clause,
        new_clause=new_clause,
        similarity=similarity,
        renumbered=renumbered,
        reordered=reordered,
        findings=findings,
        word_diff=word_diff,
    )


def compare_clauses(
    old_clauses: list[Clause],
    new_clauses: list[Clause],
    *,
    old_source: str = "old",
    new_source: str = "new",
    threshold: float = 0.30,
) -> DiffReport:
    """Align and semantically analyze two lists of parsed clauses."""
    aligned = align_clauses(old_clauses, new_clauses, threshold=threshold)
    matches = [
        analyze_clause_pair(
            old_c,
            new_c,
            similarity=sim,
            renumbered=renum,
            reordered=reord,
        )
        for old_c, new_c, sim, renum, reord in aligned
    ]
    return DiffReport(
        old_source=old_source,
        new_source=new_source,
        matches=matches,
        old_clause_count=len(old_clauses),
        new_clause_count=len(new_clauses),
    )


def get_rules_catalog() -> dict[str, Any]:
    """Return a structured summary of all built-in detection rules."""
    modals_by_tier: dict[str, list[str]] = {}
    for phrase, (tier, _pol, _rank) in MODAL_TIERS.items():
        modals_by_tier.setdefault(tier, []).append(phrase)
    for phrases in modals_by_tier.values():
        phrases.sort()

    return {
        "modal_tiers": modals_by_tier,
        "negation_terms": list(NEGATION_TERMS),
        "numeric_kinds": ["currency", "percentage", "duration", "multiplier", "number"],
        "liability_keyword_groups": {
            group: {
                "severity": cfg["severity"],
                "terms": list(cfg["terms"]),
            }
            for group, cfg in LIABILITY_KEYWORD_GROUPS.items()
        },
    }
