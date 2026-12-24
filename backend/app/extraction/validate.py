"""Field-level validation of candidate values (A3).

A candidate is accepted only if (1) it is not itself a label word (anchor dictionary or LABEL_WORDS) and
(2) it passes the field's validator, including plausibility (dates, amounts). An anchor that has no valid
value next to it produces an *uncertain* field ("label found, value unreadable"), never a garbage value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from app import normalizers as nz

# label words printed on packs that are never declaration values
LABEL_WORDS = [
    "batch no", "batch number", "b no", "lot no", "lot", "mfg date", "mfg dt", "mfg", "mfd", "date of mfg",
    "date of manufacture", "manufacturing date", "exp date", "expiry date", "expiry", "exp", "use before", "use by",
    "best before", "mrp", "m r p", "price", "per unit", "unit sale price", "incl of all taxes", "inclusive of all taxes",
    "net wt", "net qty", "net quantity", "net content", "mfg lic no", "lic no", "license no", "licence no", "date",
    "manufactured by", "marketed by", "packed by", "imported by", "consumer care", "customer care", "email", "e mail",
    "phone", "ph", "tel", "toll free", "no", "refer on flap", "see on flap", "see crimp", "see bottom", "refer bottom",
]
_LABEL_KEYS = {re.sub(r"[^a-z]", "", w) for w in LABEL_WORDS}

MIN_YEAR = 2000
MRP_MIN, MRP_MAX = 1.0, 1_000_000.0


def label_key(text: str) -> str:
    return re.sub(r"[^a-z]", "", nz.match_key(text))


def is_label_word(text: str, anchor_patterns: Optional[list] = None) -> bool:
    """True if the text is only a label (e.g. 'Batch No.', 'Mfg.Date', 'MRP'), with no value."""
    if not text.strip():
        return True
    if re.search(r"\d", text):  # digits carry a value ('120.00 incl. of all taxes', '05/2026'): not a bare label
        return False
    key = label_key(text)
    if key in _LABEL_KEYS:
        return True
    if anchor_patterns:
        k = nz.match_key(text).strip(" .:-()")
        if any(rx.fullmatch(k) for rx in anchor_patterns):
            return True
    return False


@dataclass
class Validated:
    ok: bool
    value: Any = None
    parsed: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    uncertain: bool = False  # something value-like was seen but it is implausible / partial


def _today() -> date:
    return date.today()


def validate_date(text: str, kind: str, mfg: Optional[dict[str, Any]] = None) -> Validated:
    """kind: 'mfg' (not future, >= 2000) or 'expiry' (after mfg when known; may be a relative period)."""
    d = nz.parse_month_year(text)
    if d is None:
        if kind == "expiry":
            rel = nz.parse_relative_period(text)
            if rel:
                return Validated(True, rel["raw"], {"date": None, "relative": rel})
        return Validated(False, reason="no month/year")
    if d.year < MIN_YEAR:
        return Validated(False, reason=f"year {d.year} before {MIN_YEAR}", uncertain=True)
    today = _today()
    if kind == "mfg" and (d.year, d.month) > (today.year, today.month):
        return Validated(False, reason=f"manufacture date {d.month:02d}/{d.year} is in the future", uncertain=True)
    if kind == "expiry" and mfg and (d.year, d.month) <= (mfg["year"], mfg["month"]):
        return Validated(False, reason="expiry is not after the manufacture date", uncertain=True)
    return Validated(True, d.raw, {"date": d.to_dict(), "relative": None})


def validate_mrp(text: str, line_has_mrp_anchor: bool, confidence: float = 1.0) -> Validated:
    """Valid amount with Indian currency, or an MRP anchor on the same line; plausible range and digits."""
    m = nz.parse_money(text)
    if m is None:
        return Validated(False, reason="no amount")
    if not (m.currency_token or line_has_mrp_anchor):
        return Validated(False, reason="amount without currency or MRP label on the line")
    if not (MRP_MIN <= m.amount <= MRP_MAX):
        return Validated(False, reason=f"amount {m.amount:g} outside ₹1–₹10,00,000", uncertain=True)
    raw_digits = re.sub(r"\D", "", m.raw)
    # a lone short number ('4') next to MRP is usually a misread symbol or a partly-read price
    if len(raw_digits) <= 1 and "." not in m.raw and (confidence < 0.8 or not m.currency_token):
        return Validated(False, reason=f"MRP '{m.raw}' looks partly read", uncertain=True)
    return Validated(True, m.raw, {"money": m.to_dict()})


def validate_quantity(text: str) -> Validated:
    q = nz.parse_quantity(text)
    if q is None:
        return Validated(False, reason="no number with a unit")
    if q.value <= 0:
        return Validated(False, reason="zero quantity", uncertain=True)
    return Validated(True, q.raw, {"quantity": q.to_dict()})


ENTITY_RE = re.compile(
    r"\b(ltd|limited|pvt|private|llp|inc|co|company|industries|healthcare|health\s*care|pharma|pharmaceuticals?|"
    r"laboratories|labs?|foods?|enterprises|corporation|corp|& sons|and sons|products|cosmetics|consumer|agro|"
    r"traders|exports|international|udyog|mills)\b\.?",
    re.IGNORECASE,
)
ADDRESS_TOKEN_RE = re.compile(
    r"\b(plot|no\.?|road|rd|street|st|village|vill|tehsil|teh|distt|dist|district|sector|phase|industrial\s+area|"
    r"area|pin|pincode|nagar|marg|lane|floor|building|bldg|estate|post|p\.?o|near|opp|block|gali|khasra|survey|"
    r"midc|gidc|epip|sipcot|kh\.?\s*no)\b|\d{6}",
    re.IGNORECASE,
)
URL_RE = re.compile(r"(https?://|www\.)\S+|\b[a-z0-9-]+\.(com|in|co\.in|org|net)\b", re.IGNORECASE)


def looks_like_entity(text: str) -> bool:
    """A company/organisation name: an entity suffix, no URL, and not starting with an address token."""
    if URL_RE.search(text) or not re.search(r"[A-Za-z]{3,}", text):
        return False
    if ADDRESS_TOKEN_RE.match(text.strip()):
        return False
    return bool(ENTITY_RE.search(text))


def entity_name(text: str) -> Optional[str]:
    """Name part of a line: up to and including the entity suffix(es), or title-case words before the first
    address-like token. Never returns address tokens."""
    t = text.strip(" ,;:-")
    if not t or URL_RE.search(t):
        return None
    matches = list(ENTITY_RE.finditer(t))
    if matches:
        cut = matches[0].end()
        for m in matches[1:]:
            if t[cut:m.start()].strip(" ,.") == "":
                cut = m.end()
        name = t[:cut].strip(" ,")
        return name if not ADDRESS_TOKEN_RE.match(name) else None
    addr = ADDRESS_TOKEN_RE.search(t)
    head = t[: addr.start()] if addr else t
    head = head.strip(" ,;:-")
    words = head.split()
    if words and len(words) <= 6 and all(w[:1].isupper() or w[:1] == "&" for w in words if w[:1].isalpha()):
        return head if len(head) >= 3 else None
    return None


def looks_like_person_or_department(text: str) -> bool:
    return bool(re.search(r"\b(cell|manager|officer|department|dept|executive|team|head|desk|centre|center|"
                          r"services?|division|consumer\s+care|customer\s+care)\b", text, re.IGNORECASE)) and not URL_RE.search(text)
