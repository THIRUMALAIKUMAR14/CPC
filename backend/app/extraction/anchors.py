"""Anchor phrases ('Mfd by', 'MRP', 'Net Wt', ...) located in OCR rows.

Anchors come from rules.json `accept_anchors` (grouped by the rule's `field`) plus a few built-in
groups for declarations rules.json does not give anchors for. Matching is punctuation-tolerant
('M.R.P.' == 'mrp'); anchors of 8+ characters are also matched fuzzily to absorb OCR slips
('Manufactured bv'). Overlapping hits are resolved longest-first, so 'Mfd by' (manufacturer)
beats 'mfd' (date).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

from rapidfuzz import fuzz

from app.normalizers import match_key
from app.rules_loader import RuleSet
from app.schemas import Row

STRONG_FUZZY = 90.0
WEAK_FUZZY = 75.0
FUZZY_MIN_LEN = 8

# groups with no accept_anchors in rules.json
BUILTIN_ANCHORS: dict[str, list[str]] = {
    "generic_name": ["commodity", "product name", "name of commodity", "common name", "generic name", "contents"],
    "not_for_retail_sale": ["not for retail sale", "not for retail", "for institutional use only", "for industrial use only"],
}


@dataclass
class AnchorHit:
    group: str  # rule field, e.g. 'mrp', 'manufacturer_details'
    anchor: str
    row: int
    start: int
    end: int
    score: float

    @property
    def strong(self) -> bool:
        return self.score >= STRONG_FUZZY


def _anchor_regex(anchor: str) -> re.Pattern:
    tokens = [t for t in re.split(r"[\s.]+", anchor.lower()) if t]
    body = r"[\s.:]*".join(re.escape(t) for t in tokens)
    left = r"(?<![a-z0-9])" if tokens and tokens[0][0].isalnum() else ""
    return re.compile(rf"{left}{body}(?![a-z0-9])")


@lru_cache(maxsize=8)
def _catalog(key: tuple[tuple[str, tuple[str, ...]], ...]) -> list[tuple[str, str, re.Pattern]]:
    out = []
    for group, anchors in key:
        for a in anchors:
            out.append((group, a, _anchor_regex(a)))
    # longest anchors first: they win overlaps
    out.sort(key=lambda x: len(x[1]), reverse=True)
    return out


def anchor_catalog(ruleset: RuleSet) -> list[tuple[str, str, re.Pattern]]:
    groups = {g: list(a) for g, a in ruleset.anchors_by_field.items()}
    for g, a in BUILTIN_ANCHORS.items():
        groups.setdefault(g, [])
        groups[g] += [x for x in a if x not in groups[g]]
    key = tuple(sorted((g, tuple(a)) for g, a in groups.items()))
    return _catalog(key)


def _overlaps(a: tuple[int, int], taken: Iterable[tuple[int, int]]) -> bool:
    return any(a[0] < e and a[1] > b for b, e in taken)


def find_hits(rows: list[Row], ruleset: RuleSet) -> tuple[list[AnchorHit], list[AnchorHit]]:
    """Return (strong hits, weak candidate hits) over all rows."""
    catalog = anchor_catalog(ruleset)
    strong: list[AnchorHit] = []
    weak: list[AnchorHit] = []
    for row in rows:
        text = match_key(row.text)
        taken: list[tuple[int, int]] = []
        for group, anchor, rx in catalog:
            for m in rx.finditer(text):
                span = (m.start(), m.end())
                if _overlaps(span, taken):
                    continue
                taken.append(span)
                strong.append(AnchorHit(group, anchor, row.index, m.start(), m.end(), 100.0))
        for group, anchor, _ in catalog:
            if len(anchor) < FUZZY_MIN_LEN:
                continue
            al = fuzz.partial_ratio_alignment(anchor, text, score_cutoff=WEAK_FUZZY)
            if al is None:
                continue
            span = (al.dest_start, al.dest_end)
            if _overlaps(span, taken):
                continue
            # the matched span must start and end on word boundaries of the row text
            while span[0] > 0 and text[span[0] - 1].isalnum():
                span = (span[0] - 1, span[1])
            while span[1] < len(text) and text[span[1]].isalnum():
                span = (span[0], span[1] + 1)
            score = fuzz.ratio(anchor, text[span[0]:span[1]])
            if score < WEAK_FUZZY:
                continue
            hit = AnchorHit(group, anchor, row.index, span[0], span[1], float(score))
            if hit.strong:
                taken.append(span)
                strong.append(hit)
            else:
                weak.append(hit)
    strong.sort(key=lambda h: (h.row, h.start))
    return strong, weak


def hits_for(hits: list[AnchorHit], group: str) -> list[AnchorHit]:
    return [h for h in hits if h.group == group]


def remainder(row_text: str, hit: AnchorHit, hits_in_row: list[AnchorHit]) -> str:
    """Text after the anchor up to the next anchor of a *different* group in the same row."""
    end = len(row_text)
    for h in hits_in_row:
        if h.start >= hit.end and h.group != hit.group:
            end = min(end, h.start)
    return row_text[hit.end:end].strip(" :-–|,;").lstrip(". :").strip()
