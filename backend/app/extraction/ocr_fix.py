"""OCR text normalisation (B4). Applied to a copy of each layout line; the raw OCR text is never changed and
every fix is recorded (row.fixes, and field.parsed['ocr_fixes'] for the fields built from that row).

Fixes are context-limited so they cannot corrupt ordinary words:
  - digit look-alikes (O->0, I/l/|->1, S->5, B->8) only inside tokens that are mostly digits ('5OO' -> '500')
  - 'MMYYYY' -> 'MM/YYYY' only for a leading 0 (PIN codes never start with 0) or on a line with a date label
  - units after a number (kq/KG -> kg, mI/ML -> ml, Ltr -> L; '500 9' -> '500 g' only after Net Wt/Qty)
  - currency misreadings (R5 -> ₹; '?', 'z', '<' before a price) only on MRP/price lines. 'Rs', 'Rs.' and 'RS'
    are valid currency tokens for the parser and are kept as printed, so values stay faithful to the label
  - common anchor misreadings (MRF -> MRP, Best Befor, Use Bv, Customer Car3), e-mail '@' look-alikes
"""
from __future__ import annotations

import re

from app.normalizers import normalize_text

_DIGIT_MAP = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8"})
_NUMERIC_TOKEN = re.compile(r"^[0-9OoIlSB|.,/:\-]+$")
_DATE_CONTEXT = re.compile(r"\b(mfg|mfd|manufactur\w*|exp\w*|best\s+before|use\s+(by|before)|date|dt)\b", re.IGNORECASE)
_NETQTY_CONTEXT = re.compile(r"\bnet\s*(wt|weight|qty|quantity|contents?|vol)\b", re.IGNORECASE)
_PRICE_CONTEXT = re.compile(r"\b(m\.?\s*r\.?\s*p|mrp|price|retail)\b", re.IGNORECASE)

_ANCHOR_FIXES = [
    (re.compile(r"\bM\.?\s*R\.?\s*F\b\.?(?=\s*[:₹Rr?z<\d])"), "MRP"),
    (re.compile(r"\bbest\s*befor\b", re.IGNORECASE), "Best before"),
    (re.compile(r"\buse\s*bv\b", re.IGNORECASE), "Use by"),
    (re.compile(r"\bnet\s*w[l1|]t\b", re.IGNORECASE), "Net Wt"),
    (re.compile(r"\b(customer|consumer)\s*car3\b", re.IGNORECASE), lambda m: f"{m.group(1)} care"),
    (re.compile(r"\bmfd\s*\.\s*by\b", re.IGNORECASE), "Mfd. by"),
]


_CODE_CONTEXT = re.compile(r"\b(batch|lot|b\.?\s*no|lic|licence|license|reg)\b", re.IGNORECASE)


def _fix_tokens(text: str, fixes: list[str]) -> str:
    if _CODE_CONTEXT.search(text):  # batch / licence codes legitimately mix letters and digits
        return text
    out = []
    for tok in text.split(" "):
        if not _NUMERIC_TOKEN.match(tok):
            out.append(tok)
            continue
        # convert look-alikes only inside digit runs: '5OO' -> '500', '1l0.00' -> '110.00'; a lone letter after a
        # separator is a suffix, not a digit ('79-B', '12/A')
        parts = re.split(r"([.,/:\-])", tok)
        new_parts = []
        for part in parts:
            digits = sum(c.isdigit() for c in part)
            letters = sum(c in "OoIlSB|" for c in part)
            if digits and letters and letters <= digits + 1:
                part = part.translate(_DIGIT_MAP)
            new_parts.append(part)
        new = "".join(new_parts)
        if new != tok:
            fixes.append(f"{tok!r}->{new!r}")
        out.append(new)
    return " ".join(out)


def fix_text(text: str) -> tuple[str, list[str]]:
    """Return (normalised text, list of fixes applied)."""
    fixes: list[str] = []
    s = normalize_text(text)

    def sub(rx: re.Pattern, repl, label: str) -> None:
        nonlocal s
        new = rx.sub(repl, s)
        if new != s:
            fixes.append(label)
            s = new

    for rx, repl in _ANCHOR_FIXES:
        sub(rx, repl, f"anchor:{rx.pattern[:24]}")
    s = _fix_tokens(s, fixes)
    # MMYYYY -> MM/YYYY
    def date_repl(m: re.Match) -> str:
        if m.group(1).startswith("0") or _DATE_CONTEXT.search(s):
            fixes.append(f"{m.group(0)!r}->{m.group(1)}/{m.group(2)}")
            return f"{m.group(1)}/{m.group(2)}"
        return m.group(0)
    s = re.sub(r"(?<![\d/.-])(0[1-9]|1[0-2])((?:19|20)\d{2})(?![\d/.-])", date_repl, s)
    # units after a number
    sub(re.compile(r"(?<=\d)\s*(kq|KG|Kg|kG)\b"), " kg", "unit:kg")
    sub(re.compile(r"(?<=\d)\s*(mI|ML|Ml)\b"), " ml", "unit:ml")
    sub(re.compile(r"(?<=\d)\s*(Ltr|LTR|ltr|Ltrs|LTRS)\b\.?"), " L", "unit:L")
    if _NETQTY_CONTEXT.search(s):
        sub(re.compile(r"(?<=\d)\s+9\b"), " g", "unit:9->g")
    # currency on price lines
    if _PRICE_CONTEXT.search(s):
        # 'Rs', 'Rs.' and 'RS' are already read as Indian currency and stay as printed; only misreadings change
        sub(re.compile(r"\bR5\s*(?=\d)"), "₹ ", "currency:R5->₹")
        sub(re.compile(r"(?<=[Pp])\s*[:.]?\s*[?z<]\s*(?=\d)"), " ₹ ", "currency:?->₹")
    # e-mail look-alikes
    sub(re.compile(r"(?<=\w)\s*(\(at\)|\[at\]|©)\s*(?=\w)"), "@", "email:@")
    sub(re.compile(r"(?<=\w)\s+@\s+(?=\w)"), "@", "email:@")
    # repeated full stops ('Ltd..')
    sub(re.compile(r"(?<=\w)\.{2}(?!\.)"), ".", "punct:..")
    return s, fixes
