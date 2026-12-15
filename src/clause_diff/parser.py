"""Markdown and plain-text contract/policy clause parser."""

from __future__ import annotations

import re
from pathlib import Path

from clause_diff.models import Clause

# Markdown ATX heading: "## 2.1 Payment Terms" or "### Limitation of Liability"
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

# Explicit legal section keywords: "Section 3.1: Payment", "ARTICLE IV - Liability"
_KEYWORD_SECTION_RE = re.compile(
    r"^(?P<keyword>Article|Section|Clause|Part|Schedule|Exhibit|Appendix|Annex)"
    r"\s+(?P<num>(?:[IVXLCDM]+|\d+(?:\.\d+)*|[A-Z])(?:\([a-z0-9]+\))?)"
    r"(?:\s*(?:[.:-]|--)\s*(?P<rest>.*)|\s+(?P<rest_space>.*))?$",
    re.IGNORECASE,
)

# Numbered section/clause: "1. Definitions", "2.1.3 Data Security. Provider shall..."
_NUMBERED_CLAUSE_RE = re.compile(r"^(?P<num>\d+(?:\.\d+)*)(?:\.(?!\d)|\))?\s+(?P<rest>.+)$")

# Number prefix inside a Markdown heading: "2.1 Payment Terms" or "Section 4 - Term"
_HEADING_NUM_RE = re.compile(
    r"^(?:(?P<keyword>Article|Section|Clause|Part)\s+)?"
    r"(?P<num>(?:\d+(?:\.\d+)*|[IVXLCDM]+))(?:\.(?!\d)|\))?"
    r"(?:\s*[:.-]\s*|\s+)(?P<title>.+)$",
    re.IGNORECASE,
)

# Standalone ALL-CAPS heading in plain text: "LIMITATION OF LIABILITY"
_ALL_CAPS_HEADING_RE = re.compile(r"^[A-Z][A-Z0-9\s,&/()-]{2,78}[A-Z0-9]$")

# Horizontal rule in Markdown/plain text
_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")

# Inline heading followed by body: "Confidentiality. Each party shall..."
_INLINE_TITLE_RE = re.compile(r"^(?P<title>[^.:\n]{2,72})(?P<sep>[.:])\s+(?P<body>.+)$")

# Words that typically start a sentence rather than a standalone clause title
_SENTENCE_STARTERS = {
    "if",
    "in",
    "notwithstanding",
    "subject",
    "upon",
    "unless",
    "except",
    "where",
    "when",
    "while",
    "each",
    "neither",
    "either",
    "any",
    "all",
    "no",
    "the",
    "this",
    "these",
    "customer",
    "provider",
    "vendor",
    "client",
    "company",
    "user",
    "you",
    "we",
}


def normalize_clause_number(raw: str) -> str:
    """Normalize a section/clause number for comparison (e.g. 'Section 2.1.' -> '2.1')."""
    text = raw.strip()
    text = re.sub(
        r"^(?:article|section|clause|part|schedule|exhibit|appendix|annex)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = text.strip(" .):-")
    return text.lower()


def _looks_like_inline_title(title: str) -> bool:
    """Heuristically decide if the prefix before '.' or ':' is a clause heading."""
    cleaned = title.strip()
    if not cleaned:
        return False
    words = cleaned.split()
    if len(words) > 9:
        return False
    if any(ch in cleaned for ch in (";", "?", "!")):
        return False

    first_word = re.sub(r"[^a-zA-Z]", "", words[0]).lower()
    if len(words) >= 5 and first_word in _SENTENCE_STARTERS:
        return False

    # Reject phrases that look like full clauses containing finite legal verbs.
    lower_words = {re.sub(r"[^a-z]", "", w.lower()) for w in words}
    finite_verbs = {"shall", "must", "will", "agrees", "warrants", "acknowledges", "represents"}
    return not (lower_words & finite_verbs)


def _split_inline_heading_and_body(text: str, has_following_body: bool) -> tuple[str, str]:
    """Split a numbered clause first line into (heading, inline_body)."""
    stripped = text.strip()
    if not stripped:
        return "", ""

    # Strip bold markdown wrapper around inline heading: "**Confidentiality.** Each party..."
    bold_match = re.match(r"^\*\*([^*]{2,72})\*\*\s*[.:-]?\s*(.*)$", stripped)
    if bold_match:
        heading = bold_match.group(1).strip(" .:-")
        body = bold_match.group(2).strip()
        return heading, body

    inline_match = _INLINE_TITLE_RE.match(stripped)
    if inline_match:
        candidate = inline_match.group("title").strip()
        remainder = inline_match.group("body").strip()
        if _looks_like_inline_title(candidate):
            return candidate, remainder
        return "", stripped

    # Short standalone line without trailing period followed by body lines -> heading
    words = stripped.split()
    if len(words) <= 10 and len(stripped) <= 85 and not stripped.endswith("."):
        lower_words = {re.sub(r"[^a-z]", "", w.lower()) for w in words}
        if not (lower_words & {"shall", "must", "will", "agrees", "warrants"}):
            return stripped.rstrip(":"), ""

    if has_following_body and len(words) <= 8 and len(stripped) <= 70:
        lower_words = {re.sub(r"[^a-z]", "", w.lower()) for w in words}
        if not (lower_words & {"shall", "must", "will", "agrees", "warrants"}):
            return stripped.rstrip(".:"), ""

    return "", stripped


def _extract_heading_number(heading_text: str) -> tuple[str, str]:
    """Extract optional leading section number from a Markdown heading."""
    cleaned = heading_text.strip()
    match = _HEADING_NUM_RE.match(cleaned)
    if match:
        keyword = match.group("keyword")
        num = match.group("num").strip()
        title = match.group("title").strip()
        number_label = f"{keyword} {num}" if keyword else num
        return number_label, title

    kw_match = _KEYWORD_SECTION_RE.match(cleaned)
    if kw_match:
        keyword = kw_match.group("keyword")
        num = kw_match.group("num")
        rest = (kw_match.group("rest") or kw_match.group("rest_space") or "").strip()
        return f"{keyword} {num}", rest

    return "", cleaned


def _number_level(num: str) -> int:
    """Infer nesting depth from a clause number like '2.1.3' -> 3."""
    norm = normalize_clause_number(num)
    if not norm:
        return 1
    if "." in norm:
        return len([p for p in norm.split(".") if p])
    return 1


def _has_next_body_line(lines: list[str], idx: int) -> bool:
    """Return True if a non-blank non-heading body line follows index idx."""
    j = idx + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j >= len(lines):
        return False
    nxt = lines[j].strip()
    return not (_MD_HEADING_RE.match(nxt) or _KEYWORD_SECTION_RE.match(nxt))


def _prev_nonblank_line(lines: list[str], idx: int) -> str:
    j = idx - 1
    while j >= 0:
        stripped = lines[j].strip()
        if stripped:
            return stripped
        j -= 1
    return ""


def _parse_draft_sections(text: str) -> list[dict[str, object]]:
    """Scan lines and build raw section dictionaries before final normalization."""
    lines = text.splitlines()
    has_markdown_headings = any(
        _MD_HEADING_RE.match(line.strip()) for line in lines if line.strip()
    )

    sections: list[dict[str, object]] = []
    preamble_lines: list[str] = []
    preamble_start: int | None = None
    preamble_end: int | None = None
    in_code_fence = False

    i = 0
    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()
        line_no = i + 1

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_fence = not in_code_fence
            if sections:
                sections[-1]["body_lines"].append(raw_line)  # type: ignore[union-attr]
                sections[-1]["end_line"] = line_no
            else:
                if preamble_start is None:
                    preamble_start = line_no
                preamble_end = line_no
                preamble_lines.append(raw_line)
            i += 1
            continue

        if in_code_fence:
            if sections:
                sections[-1]["body_lines"].append(raw_line)  # type: ignore[union-attr]
                sections[-1]["end_line"] = line_no
            else:
                if preamble_start is None:
                    preamble_start = line_no
                preamble_end = line_no
                preamble_lines.append(raw_line)
            i += 1
            continue

        # Setext Markdown heading: "Heading\n=======" or "Heading\n-------"
        if (
            stripped
            and i + 1 < len(lines)
            and re.match(r"^(?:={3,}|-{3,})\s*$", lines[i + 1].strip())
            and not _HR_RE.match(stripped)
        ):
            underline = lines[i + 1].strip()
            level = 1 if underline.startswith("=") else 2
            number, heading = _extract_heading_number(stripped)
            sections.append(
                {
                    "number": number,
                    "heading": heading,
                    "body_lines": [],
                    "raw_header": stripped,
                    "start_line": line_no,
                    "end_line": line_no + 1,
                    "level": level,
                    "is_md_heading": True,
                }
            )
            i += 2
            continue

        # ATX Markdown heading
        md_match = _MD_HEADING_RE.match(stripped)
        if md_match:
            level = len(md_match.group(1))
            raw_heading = md_match.group(2).strip()
            number, heading = _extract_heading_number(raw_heading)
            sections.append(
                {
                    "number": number,
                    "heading": heading,
                    "body_lines": [],
                    "raw_header": stripped,
                    "start_line": line_no,
                    "end_line": line_no,
                    "level": level,
                    "is_md_heading": True,
                }
            )
            i += 1
            continue

        # Explicit legal keyword heading ("Section 4.1 - Liability", "ARTICLE II. TERM")
        kw_match = _KEYWORD_SECTION_RE.match(stripped)
        if kw_match and not raw_line.startswith((" ", "\t")):
            keyword = kw_match.group("keyword")
            num = kw_match.group("num")
            rest = (kw_match.group("rest") or kw_match.group("rest_space") or "").strip()
            heading, inline_body = _split_inline_heading_and_body(
                rest, _has_next_body_line(lines, i)
            )
            body_lines = [inline_body] if inline_body else []
            sections.append(
                {
                    "number": f"{keyword} {num}",
                    "heading": heading,
                    "body_lines": body_lines,
                    "raw_header": stripped,
                    "start_line": line_no,
                    "end_line": line_no,
                    "level": _number_level(num),
                    "is_md_heading": False,
                }
            )
            i += 1
            continue

        # Numbered clause ("1. Definitions", "2.1.3 Data Security. ...")
        num_match = _NUMBERED_CLAUSE_RE.match(stripped)
        if num_match and not raw_line.startswith((" ", "\t")):
            num = num_match.group("num")
            rest = num_match.group("rest").strip()
            prev_line = _prev_nonblank_line(lines, i)
            is_multi_level = "." in num
            # Avoid breaking inline enumerated lists inside a clause that introduced them with ':'
            looks_like_inline_list = (
                not is_multi_level
                and prev_line.endswith(":")
                and has_markdown_headings
                and len(rest) < 160
            )
            if not looks_like_inline_list:
                heading, inline_body = _split_inline_heading_and_body(
                    rest, _has_next_body_line(lines, i)
                )
                body_lines = [inline_body] if inline_body else []
                sections.append(
                    {
                        "number": num,
                        "heading": heading,
                        "body_lines": body_lines,
                        "raw_header": stripped,
                        "start_line": line_no,
                        "end_line": line_no,
                        "level": _number_level(num),
                        "is_md_heading": False,
                    }
                )
                i += 1
                continue

        # Standalone ALL-CAPS heading in plain text
        prev_is_blank = i == 0 or not lines[i - 1].strip()
        if (
            not has_markdown_headings
            and prev_is_blank
            and not raw_line.startswith((" ", "\t"))
            and _ALL_CAPS_HEADING_RE.match(stripped)
            and len(stripped.split()) <= 10
            and _has_next_body_line(lines, i)
        ):
            sections.append(
                {
                    "number": "",
                    "heading": stripped.title(),
                    "body_lines": [],
                    "raw_header": stripped,
                    "start_line": line_no,
                    "end_line": line_no,
                    "level": 1,
                    "is_md_heading": False,
                }
            )
            i += 1
            continue

        # Regular content line
        if sections:
            sections[-1]["body_lines"].append(raw_line)  # type: ignore[union-attr]
            if stripped:
                sections[-1]["end_line"] = line_no
        else:
            if stripped and not _HR_RE.match(stripped):
                if preamble_start is None:
                    preamble_start = line_no
                preamble_end = line_no
            if preamble_start is not None:
                preamble_lines.append(raw_line)
        i += 1

    # Drop empty document title or empty container headings when child sections follow
    filtered_sections: list[dict[str, object]] = []
    for idx, sec in enumerate(sections):
        body_text = "\n".join(sec["body_lines"]).strip()  # type: ignore[arg-type]
        if not body_text and idx + 1 < len(sections):
            next_sec = sections[idx + 1]
            is_doc_title = (
                idx == 0 and sec["is_md_heading"] and sec["level"] == 1 and not sec["number"]
            )
            is_empty_parent = (
                int(next_sec["level"]) > int(sec["level"])  # type: ignore[arg-type]
                and bool(sec["is_md_heading"])
            )
            if is_doc_title or is_empty_parent:
                continue
        filtered_sections.append(sec)

    # Prepend preamble if present
    preamble_body = "\n".join(preamble_lines).strip()
    if preamble_body and filtered_sections:
        filtered_sections.insert(
            0,
            {
                "number": "Preamble",
                "heading": "Preamble",
                "body_lines": preamble_body.splitlines(),
                "raw_header": "Preamble",
                "start_line": preamble_start or 1,
                "end_line": preamble_end or 1,
                "level": 1,
                "is_md_heading": False,
            },
        )

    return filtered_sections


def _parse_paragraphs_fallback(text: str) -> list[Clause]:
    """Fallback parser when a document has no headings or numbered clauses."""
    clauses: list[Clause] = []
    lines = text.splitlines()
    buf: list[str] = []
    start_line: int | None = None
    end_line = 0

    def flush() -> None:
        nonlocal buf, start_line, end_line
        body = "\n".join(buf).strip()
        if body:
            idx = len(clauses)
            cid = f"P{idx + 1}"
            clauses.append(
                Clause(
                    id=cid,
                    number=cid,
                    heading="",
                    body=body,
                    raw_text=body,
                    start_line=start_line or 1,
                    end_line=end_line or (start_line or 1),
                    index=idx,
                    level=1,
                )
            )
        buf = []
        start_line = None

    for line_no, raw_line in enumerate(lines, start=1):
        if not raw_line.strip():
            flush()
        else:
            if start_line is None:
                start_line = line_no
            end_line = line_no
            buf.append(raw_line)
    flush()
    return clauses


def parse_document(text: str) -> list[Clause]:
    """Split a Markdown or plain-text agreement/policy into structured Clause objects."""
    if not text or not text.strip():
        return []

    draft_sections = _parse_draft_sections(text)
    if not draft_sections:
        return _parse_paragraphs_fallback(text)

    clauses: list[Clause] = []
    seen_ids: dict[str, int] = {}

    for idx, sec in enumerate(draft_sections):
        number = str(sec["number"]).strip()
        heading = str(sec["heading"]).strip()
        body = "\n".join(sec["body_lines"]).strip()  # type: ignore[arg-type]
        raw_header = str(sec["raw_header"]).strip()
        raw_text = f"{raw_header}\n{body}".strip() if body else raw_header

        base_id = normalize_clause_number(number) or f"sec-{idx + 1}"
        count = seen_ids.get(base_id, 0) + 1
        seen_ids[base_id] = count
        clause_id = base_id if count == 1 else f"{base_id}#{count}"

        clauses.append(
            Clause(
                id=clause_id,
                number=number,
                heading=heading,
                body=body,
                raw_text=raw_text,
                start_line=int(sec["start_line"]),  # type: ignore[arg-type]
                end_line=int(sec["end_line"]),  # type: ignore[arg-type]
                index=idx,
                level=int(sec["level"]),  # type: ignore[arg-type]
            )
        )

    return clauses


def parse_file(path: str | Path) -> list[Clause]:
    """Read a UTF-8 file from disk and parse it into clauses."""
    file_path = Path(path)
    content = file_path.read_text(encoding="utf-8-sig")
    return parse_document(content)
