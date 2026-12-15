"""Clause alignment engine supporting renumbering and reordering."""

from __future__ import annotations

import difflib
import math
import re
from collections import Counter

from clause_diff.models import Clause
from clause_diff.parser import normalize_clause_number

_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_WHITESPACE_RE = re.compile(r"\s+")

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "with",
    }
)


def normalize_text(text: str) -> str:
    """Normalize text for exact equality comparisons (case/whitespace collapsed)."""
    return _WHITESPACE_RE.sub(" ", text.strip()).lower()


def tokenize_for_similarity(text: str) -> list[str]:
    """Tokenize text into lowercase alphanumeric tokens excluding generic stopwords."""
    tokens = _WORD_RE.findall(text.lower())
    filtered = [tok for tok in tokens if tok not in _STOPWORDS]
    return filtered if filtered else tokens


def _build_idf(docs: list[list[str]]) -> dict[str, float]:
    """Compute smoothed IDF weights over all clauses from both documents."""
    total_docs = len(docs)
    if total_docs == 0:
        return {}
    df: Counter[str] = Counter()
    for tokens in docs:
        for token in set(tokens):
            df[token] += 1
    return {token: math.log((total_docs + 1.0) / (freq + 1.0)) + 1.0 for token, freq in df.items()}


def _tfidf_vector(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    if not tokens:
        return {}
    tf = Counter(tokens)
    length = float(len(tokens))
    return {tok: (count / length) * idf.get(tok, 1.0) for tok, count in tf.items()}


def _cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    dot = sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
    if dot <= 0.0:
        return 0.0
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return min(1.0, dot / (norm_a * norm_b))


def _jaccard_similarity(tokens_a: list[str], tokens_b: list[str]) -> float:
    set_a = set(tokens_a)
    set_b = set(tokens_b)
    if not set_a or not set_b:
        return 0.0
    union = set_a | set_b
    return len(set_a & set_b) / len(union)


def _heading_similarity(heading_a: str, heading_b: str) -> float:
    norm_a = normalize_text(heading_a)
    norm_b = normalize_text(heading_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    toks_a = tokenize_for_similarity(norm_a)
    toks_b = tokenize_for_similarity(norm_b)
    jaccard = _jaccard_similarity(toks_a, toks_b)
    seq = difflib.SequenceMatcher(None, norm_a, norm_b).ratio()
    return 0.5 * jaccard + 0.5 * seq


def compute_clause_similarity(
    old: Clause,
    new: Clause,
    old_vec: dict[str, float],
    new_vec: dict[str, float],
    old_tokens: list[str],
    new_tokens: list[str],
) -> float:
    """Compute composite heading + body similarity in [0.0, 1.0]."""
    old_full = normalize_text(old.full_text)
    new_full = normalize_text(new.full_text)
    if old_full == new_full and old_full:
        return 1.0

    cosine = _cosine_similarity(old_vec, new_vec)
    jaccard = _jaccard_similarity(old_tokens, new_tokens)
    seq_body = difflib.SequenceMatcher(
        None,
        normalize_text(old.body or old.full_text),
        normalize_text(new.body or new.full_text),
    ).quick_ratio()
    body_sim = 0.55 * cosine + 0.25 * jaccard + 0.20 * seq_body

    has_old_heading = bool(old.heading.strip())
    has_new_heading = bool(new.heading.strip())
    if has_old_heading and has_new_heading:
        head_sim = _heading_similarity(old.heading, new.heading)
        if not old.body.strip() and not new.body.strip():
            return head_sim
        # Strong heading match anchors clauses even after heavy legal rewrites
        if head_sim >= 0.85:
            return min(
                1.0, max(0.35 * head_sim + 0.65 * body_sim, 0.45 * head_sim + 0.55 * body_sim)
            )
        return min(1.0, 0.35 * head_sim + 0.65 * body_sim)

    return min(1.0, body_sim)


def _hungarian_max_weight(weights: list[list[float]]) -> list[tuple[int, int]]:
    """Solve rectangular maximum-weight bipartite matching via Kuhn-Munkres."""
    rows = len(weights)
    cols = len(weights[0]) if rows else 0
    if rows == 0 or cols == 0:
        return []

    size = max(rows, cols)
    max_val = max((max(row) for row in weights), default=0.0) + 1.0

    # Build 1-indexed square cost matrix to minimize
    cost = [[max_val] * (size + 1) for _ in range(size + 1)]
    for i in range(rows):
        for j in range(cols):
            cost[i + 1][j + 1] = max_val - weights[i][j]

    u = [0.0] * (size + 1)
    v = [0.0] * (size + 1)
    p = [0] * (size + 1)
    way = [0] * (size + 1)

    for i in range(1, size + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (size + 1)
        used = [False] * (size + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, size + 1):
                if not used[j]:
                    cur = cost[i0][j] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(size + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assignments: list[tuple[int, int]] = []
    for j in range(1, size + 1):
        i = p[j]
        if 1 <= i <= rows and 1 <= j <= cols:
            assignments.append((i - 1, j - 1))
    assignments.sort()
    return assignments


def _lis_indices(values: list[int]) -> set[int]:
    """Return the set of values belonging to a Longest Increasing Subsequence."""
    if not values:
        return set()
    n = len(values)
    dp = [1] * n
    prev = [-1] * n
    for i in range(n):
        for j in range(i):
            if values[j] < values[i] and dp[j] + 1 > dp[i]:
                dp[i] = dp[j] + 1
                prev[i] = j
    best_end = max(range(n), key=lambda idx: dp[idx])
    keep: set[int] = set()
    cur = best_end
    while cur != -1:
        keep.add(values[cur])
        cur = prev[cur]
    return keep


def is_renumbered(old: Clause, new: Clause) -> bool:
    """Return True if both clauses carry section numbers that changed."""
    old_num = normalize_clause_number(old.number)
    new_num = normalize_clause_number(new.number)
    if not old_num or not new_num:
        return False
    return old_num != new_num


def align_clauses(
    old_clauses: list[Clause],
    new_clauses: list[Clause],
    *,
    threshold: float = 0.30,
) -> list[tuple[Clause | None, Clause | None, float, bool, bool]]:
    """Align clauses from two document versions.

    Returns an ordered list of tuples:
        (old_clause, new_clause, similarity, renumbered, reordered)
    """
    if not old_clauses and not new_clauses:
        return []
    if not old_clauses:
        return [(None, new, 0.0, False, False) for new in new_clauses]
    if not new_clauses:
        return [(old, None, 0.0, False, False) for old in old_clauses]

    old_tokens = [tokenize_for_similarity(c.body or c.full_text) for c in old_clauses]
    new_tokens = [tokenize_for_similarity(c.body or c.full_text) for c in new_clauses]
    idf = _build_idf(old_tokens + new_tokens)
    old_vecs = [_tfidf_vector(toks, idf) for toks in old_tokens]
    new_vecs = [_tfidf_vector(toks, idf) for toks in new_tokens]

    # Pass 1: exact normalized full-text matches (preserves order for duplicates)
    matched_pairs: dict[int, tuple[int, float]] = {}
    used_old: set[int] = set()
    used_new: set[int] = set()

    new_by_exact: dict[str, list[int]] = {}
    for j, nc in enumerate(new_clauses):
        key = normalize_text(nc.full_text)
        if key:
            new_by_exact.setdefault(key, []).append(j)

    for i, oc in enumerate(old_clauses):
        key = normalize_text(oc.full_text)
        candidates = new_by_exact.get(key)
        if not candidates:
            continue
        # Prefer same normalized clause number when duplicates exist
        chosen: int | None = None
        old_norm_num = normalize_clause_number(oc.number)
        for j in candidates:
            if j in used_new:
                continue
            if old_norm_num and normalize_clause_number(new_clauses[j].number) == old_norm_num:
                chosen = j
                break
        if chosen is None:
            for j in candidates:
                if j not in used_new:
                    chosen = j
                    break
        if chosen is not None:
            matched_pairs[i] = (chosen, 1.0)
            used_old.add(i)
            used_new.add(chosen)

    # Pass 2: optimal bipartite matching over remaining clauses
    rem_old = [i for i in range(len(old_clauses)) if i not in used_old]
    rem_new = [j for j in range(len(new_clauses)) if j not in used_new]

    if rem_old and rem_new:
        raw_sims: list[list[float]] = []
        weighted_sims: list[list[float]] = []
        max_len = max(len(old_clauses), len(new_clauses), 1)

        for i in rem_old:
            raw_row: list[float] = []
            weight_row: list[float] = []
            oc = old_clauses[i]
            old_num = normalize_clause_number(oc.number)
            for j in rem_new:
                nc = new_clauses[j]
                sim = compute_clause_similarity(
                    oc, nc, old_vecs[i], new_vecs[j], old_tokens[i], new_tokens[j]
                )
                raw_row.append(sim)
                # Tiny tie-breaker for identical numbering / relative position
                tie_bonus = 0.0
                if sim >= threshold:
                    if old_num and old_num == normalize_clause_number(nc.number):
                        tie_bonus += 0.015
                    pos_dist = abs(oc.index - nc.index) / float(max_len)
                    tie_bonus += 0.005 * (1.0 - pos_dist)
                weight_row.append(sim + tie_bonus if sim >= threshold else 0.0)
            raw_sims.append(raw_row)
            weighted_sims.append(weight_row)

        for r_idx, c_idx in _hungarian_max_weight(weighted_sims):
            sim = raw_sims[r_idx][c_idx]
            if sim >= threshold:
                orig_i = rem_old[r_idx]
                orig_j = rem_new[c_idx]
                matched_pairs[orig_i] = (orig_j, sim)
                used_old.add(orig_i)
                used_new.add(orig_j)

    # Detect genuine reordering via LIS of old indices ordered by new index
    new_to_old: dict[int, tuple[int, float]] = {
        j: (i, sim) for i, (j, sim) in matched_pairs.items()
    }
    ordered_old_indices = [new_to_old[j][0] for j in sorted(new_to_old)]
    in_order_old = _lis_indices(ordered_old_indices)

    # Interleave removed old clauses near their original position relative to new order
    removed_old = [i for i in range(len(old_clauses)) if i not in used_old]
    removed_before_new: dict[int, list[int]] = {}
    trailing_removed: list[int] = []

    for old_i in removed_old:
        # Anchor before the earliest matched clause that originally followed old_i
        anchor_new: int | None = None
        for next_old_i in range(old_i + 1, len(old_clauses)):
            if next_old_i in matched_pairs:
                anchor_new = matched_pairs[next_old_i][0]
                break
        if anchor_new is not None:
            removed_before_new.setdefault(anchor_new, []).append(old_i)
        else:
            trailing_removed.append(old_i)

    results: list[tuple[Clause | None, Clause | None, float, bool, bool]] = []
    for j, nc in enumerate(new_clauses):
        for rem_i in removed_before_new.get(j, []):
            results.append((old_clauses[rem_i], None, 0.0, False, False))
        if j in new_to_old:
            old_i, sim = new_to_old[j]
            oc = old_clauses[old_i]
            renum = is_renumbered(oc, nc)
            reord = old_i not in in_order_old
            results.append((oc, nc, sim, renum, reord))
        else:
            results.append((None, nc, 0.0, False, False))

    for rem_i in trailing_removed:
        results.append((old_clauses[rem_i], None, 0.0, False, False))

    return results
