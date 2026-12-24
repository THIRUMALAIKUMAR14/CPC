"""Text normalisation and parsing of label values (quantities, money, dates, addresses, contacts)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Any, Optional

import pint

# --------------------------------------------------------------------------- text


_PUNCT_MAP = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "×": "x", "✕": "x", "✖": "x", " ": " ",
}


def normalize_text(text: str) -> str:
    """NFKC, straight quotes/dashes, '×' -> 'x', single spaces. Case is kept."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    for a, b in _PUNCT_MAP.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


def match_key(text: str) -> str:
    """Lower-case form used for anchor and keyword matching ('M.R.P.:' -> 'm.r.p.:')."""
    return normalize_text(text).lower()


def to_float(num: str) -> Optional[float]:
    """'1,250.50' -> 1250.5, '0,5' -> 0.5, '1.000' stays 1.0 (decimal point)."""
    s = num.strip().replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 and head else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


# --------------------------------------------------------------------------- units / quantities

_UNIT_ALIASES: dict[str, tuple[str, str]] = {}  # alias -> (canonical, kind)


def _register(kind: str, canonical: str, *aliases: str) -> None:
    for a in (canonical, *aliases):
        _UNIT_ALIASES[a.lower()] = (canonical, kind)


_register("mass", "mg", "milligram", "milligrams")
_register("mass", "g", "gm", "gms", "gram", "grams", "gramme", "grammes", "grm")
_register("mass", "kg", "kgs", "kilo", "kilos", "kilogram", "kilograms", "kilogramme")
_register("volume", "ml", "mls", "millilitre", "millilitres", "milliliter", "milliliters", "cc")
_register("volume", "cl", "centilitre", "centiliter")
_register("volume", "L", "l", "lt", "ltr", "ltrs", "litre", "litres", "liter", "liters")
_register("length", "mm", "millimetre", "millimeter", "millimetres", "millimeters")
_register("length", "cm", "centimetre", "centimeter", "centimetres", "centimeters", "cms")
_register("length", "m", "mtr", "mtrs", "metre", "metres", "meter", "meters")
_register("length", "km", "kilometre", "kilometer")
_register("area", "m2", "sq m", "sq. m", "sq.m", "sqm", "m²", "square metre", "square meter")
_register("area", "dm2", "sq dm", "sq. dm", "dm²", "square decimetre")
_register("area", "cm2", "sq cm", "sq. cm", "cm²", "square centimetre")
_register(
    "number", "count", "n", "u", "unit", "units", "piece", "pieces", "pcs", "pc", "nos", "no", "no.",
    "number", "numbers", "pair", "pairs", "set", "sets", "sheets", "sheet", "pulls", "bags", "sachets",
    "tablets", "capsules", "sticks", "rolls", "tea bags", "pouches", "packets", "bars", "cakes",
)
# non-SI units: recognised so they can be flagged (Rule 13(5)); kind is the SI kind they measure
_register("mass", "oz", "ounce", "ounces")
_register("volume", "fl oz", "fl. oz", "fl.oz", "fluid ounce", "fluid ounces")
_register("mass", "lb", "lbs", "pound", "pounds")
_register("length", "inch", "inches", "in.")
_register("length", "ft", "feet", "foot")
_register("length", "yard", "yards", "yd")
_register("volume", "gallon", "gallons", "gal")
_register("volume", "pint", "pints")
_register("volume", "quart", "quarts")

NON_SI_CANONICAL = {"oz", "fl oz", "lb", "inch", "ft", "yard", "gallon", "pint", "quart"}
BASE_UNIT = {"mass": "g", "volume": "ml", "length": "cm", "area": "cm2", "number": "count"}

_PINT_NAME = {
    "mg": "milligram", "g": "gram", "kg": "kilogram", "ml": "milliliter", "cl": "centiliter", "L": "liter",
    "mm": "millimeter", "cm": "centimeter", "m": "meter", "km": "kilometer", "m2": "meter**2",
    "dm2": "decimeter**2", "cm2": "centimeter**2", "oz": "avoirdupois_ounce", "fl oz": "US_fluid_ounce",
    "lb": "avoirdupois_pound", "inch": "inch", "ft": "foot", "yard": "yard", "gallon": "US_liquid_gallon",
    "pint": "US_liquid_pint", "quart": "US_liquid_quart",
}
_PINT_BASE = {"mass": "gram", "volume": "milliliter", "length": "centimeter", "area": "centimeter**2"}


@lru_cache(maxsize=1)
def _ureg() -> pint.UnitRegistry:
    return pint.UnitRegistry()


def canonical_unit(token: str) -> Optional[tuple[str, str]]:
    """'Gms' -> ('g', 'mass'); returns None for unknown tokens."""
    t = re.sub(r"\s+", " ", token.strip().lower())
    if t in _UNIT_ALIASES:
        return _UNIT_ALIASES[t]
    t2 = t.rstrip(".")
    return _UNIT_ALIASES.get(t2)


def to_base(value: float, unit: str) -> tuple[float, str]:
    """Convert a value in a canonical unit to the base unit of its kind (g, ml, cm, cm2, count)."""
    info = canonical_unit(unit)
    if info is None:
        raise ValueError(f"unknown unit {unit!r}")
    canon, kind = info
    if kind == "number":
        return float(value), kind
    q = _ureg().Quantity(value, _PINT_NAME[canon]).to(_PINT_BASE[kind])
    return round(float(q.magnitude), 6), kind


# longest aliases first so 'fl oz' wins over 'oz' and 'kg' over 'g'
_UNIT_PATTERN = "|".join(
    re.escape(a) for a in sorted(_UNIT_ALIASES, key=len, reverse=True) if a not in ("no", "no.", "number", "numbers", "n", "u")
)
_NUM = r"\d+(?:[.,]\d+)?"
_QTY_RE = re.compile(rf"(?<![\w.])(?P<num>{_NUM})\s*(?P<unit>{_UNIT_PATTERN}|N\b|U\b)(?![a-z])", re.IGNORECASE)
_COUNT_PREFIX_RE = re.compile(r"\b(?:nos?\.?|number|n|u)\s*[:\-]?\s*(?P<num>\d+)\b", re.IGNORECASE)
_MULTIPACK_RE = re.compile(
    rf"(?P<count>\d+)\s*(?:n|nos?|number|pcs|packs?|units?)?\s*[x×*]\s*(?P<each>{_NUM})\s*(?P<unit>{_UNIT_PATTERN})(?![a-z])",
    re.IGNORECASE,
)


@dataclass
class ParsedQuantity:
    value: float
    unit: str  # canonical unit, e.g. 'g', 'kg', 'L', 'count'
    unit_raw: str
    qty_kind: str
    base_value: float
    raw: str
    compound: bool = False
    non_si: bool = False
    parts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _quantity_matches(text: str) -> list[re.Match]:
    out = []
    for m in _QTY_RE.finditer(text):
        before = text[max(0, m.start() - 6):m.start()].lower()
        if re.search(r"(per|/)\s*$", before):  # 'Rs 0.24 per g', '₹24/100 g' -> unit price, not a quantity
            continue
        # skip 'x' followed quantity inside multipack expression '10 x 50 g' (handled separately)
        if re.search(r"(?<![a-z])[x×*]\s*$", before):
            continue
        out.append(m)
    return out


def parse_quantities(text: str) -> list[ParsedQuantity]:
    """All quantity expressions in a text (compound '1 kg 500 g' becomes one entry)."""
    s = normalize_text(text)
    results: list[ParsedQuantity] = []
    matches = _quantity_matches(s)
    i = 0
    while i < len(matches):
        m = matches[i]
        value = to_float(m.group("num"))
        info = canonical_unit(m.group("unit"))
        if value is None or info is None:
            i += 1
            continue
        canon, kind = info
        base, _ = to_base(value, canon)
        pq = ParsedQuantity(
            value=value, unit=canon, unit_raw=m.group("unit"), qty_kind=kind, base_value=base,
            raw=m.group(0), non_si=canon in NON_SI_CANONICAL,
            parts=[{"value": value, "unit": canon}],
        )
        # compound: '1 kg 500 g', '2 m 50 cm' (same kind, smaller unit, directly adjacent)
        if i + 1 < len(matches):
            n = matches[i + 1]
            between = s[m.end():n.start()]
            ninfo = canonical_unit(n.group("unit"))
            nval = to_float(n.group("num"))
            if ninfo and nval is not None and ninfo[1] == kind and kind != "number" and re.fullmatch(r"\s*(and|&|\+)?\s*", between):
                nbase, _ = to_base(nval, ninfo[0])
                if nbase < base:
                    pq.base_value = round(base + nbase, 6)
                    pq.compound = True
                    pq.raw = s[m.start():n.end()]
                    pq.parts.append({"value": nval, "unit": ninfo[0]})
                    i += 1
        results.append(pq)
        i += 1
    if not results:
        m = _COUNT_PREFIX_RE.search(s)
        if m:
            v = float(m.group("num"))
            results.append(ParsedQuantity(v, "count", "N", "number", v, m.group(0), parts=[{"value": v, "unit": "count"}]))
    return results


def parse_quantity(text: str) -> Optional[ParsedQuantity]:
    """First SI quantity in the text (falls back to the first quantity of any system)."""
    qs = parse_quantities(text)
    for q in qs:
        if not q.non_si:
            return q
    return qs[0] if qs else None


@dataclass
class ParsedMultipack:
    count: int
    each_value: float
    each_unit: str
    each_base: float
    total_base: float
    qty_kind: str
    raw: str


def parse_multipack(text: str) -> Optional[ParsedMultipack]:
    m = _MULTIPACK_RE.search(normalize_text(text))
    if not m:
        return None
    each = to_float(m.group("each"))
    info = canonical_unit(m.group("unit"))
    if each is None or info is None:
        return None
    count = int(m.group("count"))
    base, kind = to_base(each, info[0])
    return ParsedMultipack(count, each, info[0], base, round(base * count, 6), kind, m.group(0))


def find_non_si_units(text: str, patterns: list[str]) -> list[str]:
    """Return the non-SI unit patterns (from rules.json) that occur after a number in the text."""
    s = match_key(text)
    found = []
    for pat in patterns:
        if re.search(rf"\d\s*(?:{pat})(?![a-z])", s, re.IGNORECASE):
            found.append(pat.replace("\\", ""))
    return found


# --------------------------------------------------------------------------- money

_CURRENCY_TOKENS = {"₹": "₹", "rs": "rs", "rs.": "rs.", "inr": "inr", "rupees": "rupees", "re": "re", "re.": "re."}
_MONEY_RE = re.compile(
    r"(?P<cur>₹|\brs\.?|\binr\b|\brupees\b|\bre\.?)\s*[:.]?\s*(?P<amt>\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s*(?:/-)?",
    re.IGNORECASE,
)
_BARE_AMOUNT_RE = re.compile(r"(?<![\w.])(?P<amt>\d+(?:\.\d{1,2})?)\s*(?:/-)?(?!\s*(?:%|[a-z]))", re.IGNORECASE)


@dataclass
class ParsedMoney:
    amount: float
    currency_token: Optional[str]
    is_indian_currency: bool
    raw: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_money(text: str) -> Optional[ParsedMoney]:
    """'MRP ₹ 120.00 (incl. of all taxes)' -> ParsedMoney(120.0, '₹', True)."""
    s = normalize_text(text)
    m = _MONEY_RE.search(s)
    if m:
        amt = to_float(m.group("amt"))
        if amt is not None:
            tok = m.group("cur").lower()
            return ParsedMoney(amt, m.group("cur"), tok.rstrip(".") in ("₹", "rs", "inr", "rupees", "re"), m.group(0).strip())
    # no currency symbol: take the first bare amount after an MRP anchor if any
    anchor = re.search(r"m\.?\s*r\.?\s*p\.?|retail\s+price", s, re.IGNORECASE)
    tail = s[anchor.end():] if anchor else s
    for m2 in _BARE_AMOUNT_RE.finditer(tail):
        amt = to_float(m2.group("amt"))
        if amt is not None and amt > 0:
            return ParsedMoney(amt, None, False, m2.group(0).strip())
    return None


def has_indian_currency(text: str, patterns: list[str]) -> bool:
    s = match_key(text)
    for p in patterns:
        p = p.lower()
        if p == "₹":
            if "₹" in s:
                return True
        elif re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", s):
            return True
    return False


# --------------------------------------------------------------------------- dates

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5,
    "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)"), "dmy"),
    (re.compile(r"(?<!\d)(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?!\d)"), "ymd"),
    (re.compile(rf"(?<!\d)(\d{{1,2}})\s*[-./ ]?\s*({_MON})\.?\s*[-./' ]?\s*(\d{{4}}|\d{{2}})(?!\d)", re.IGNORECASE), "d_mon_y"),
    (re.compile(rf"\b({_MON})\.?\s*[-./' ,]?\s*(\d{{4}}|\d{{2}})(?!\d)", re.IGNORECASE), "mon_y"),
    (re.compile(r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{4})(?!\d)"), "my"),
    (re.compile(r"(?<!\d)(\d{4})\s*[./-]\s*(\d{1,2})(?!\d)"), "ym"),
    (re.compile(r"(?<![\d.])(\d{1,2})\s*[./-]\s*(\d{2})(?![\d./-])"), "my2"),
]


@dataclass
class ParsedDate:
    month: int
    year: int
    day: Optional[int]
    raw: str
    method: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def iso_month(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


def _year(y: str) -> int:
    v = int(y)
    return 2000 + v if v < 100 else v


def _valid(month: int, year: int, day: Optional[int] = None) -> bool:
    if not (1 <= month <= 12 and 1990 <= year <= 2100):
        return False
    return day is None or 1 <= day <= 31


def parse_month_year(text: str) -> Optional[ParsedDate]:
    """Month and year in words, numerals or both (Explanation I to 6(1)(g))."""
    s = normalize_text(text)
    for rx, kind in _DATE_PATTERNS:
        for m in rx.finditer(s):
            g = m.groups()
            day = None
            if kind == "dmy":
                day, month, year = int(g[0]), int(g[1]), _year(g[2])
            elif kind == "ymd":
                year, month, day = int(g[0]), int(g[1]), int(g[2])
            elif kind == "d_mon_y":
                day, month, year = int(g[0]), _MONTHS[g[1].lower()], _year(g[2])
            elif kind == "mon_y":
                month, year = _MONTHS[g[0].lower()], _year(g[1])
            elif kind in ("my", "my2"):
                month, year = int(g[0]), _year(g[1])
            else:  # ym
                year, month = int(g[0]), int(g[1])
            if _valid(month, year, day):
                return ParsedDate(month, year, day, m.group(0).strip(), kind)
    return _dateparser_fallback(s)


def _dateparser_fallback(s: str) -> Optional[ParsedDate]:
    if not re.search(r"\d{4}", s) or not re.search(rf"\b({_MON})", s, re.IGNORECASE):
        return None
    import dateparser  # imported lazily: slow first import

    dt = dateparser.parse(s, settings={"DATE_ORDER": "DMY", "PREFER_DAY_OF_MONTH": "first", "STRICT_PARSING": False})
    if isinstance(dt, datetime) and _valid(dt.month, dt.year):
        return ParsedDate(dt.month, dt.year, None, s, "dateparser")
    return None


_RELATIVE_RE = re.compile(
    r"(?P<n>\d{1,3})\s*(?P<unit>months?|mths?|mnths?|days?|weeks?|years?|yrs?)\b(?:\s*(?:from|after|of)\s*(?P<ref>[a-z. ]{2,30}))?",
    re.IGNORECASE,
)


def parse_relative_period(text: str) -> Optional[dict[str, Any]]:
    """'Best before 12 months from mfg' -> {'months': 12, 'raw': ...}."""
    m = _RELATIVE_RE.search(normalize_text(text))
    if not m:
        return None
    n = int(m.group("n"))
    unit = m.group("unit").lower()
    if unit.startswith(("day",)):
        months = round(n / 30, 2)
    elif unit.startswith("week"):
        months = round(n / 4.345, 2)
    elif unit.startswith(("year", "yr")):
        months = n * 12
    else:
        months = n
    return {"value": n, "unit": unit, "months": months, "reference": (m.group("ref") or "").strip(), "raw": m.group(0)}


# --------------------------------------------------------------------------- address

INDIAN_STATES = [
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana",
    "himachal pradesh", "jharkhand", "karnataka", "kerala", "madhya pradesh", "maharashtra", "manipur",
    "meghalaya", "mizoram", "nagaland", "odisha", "orissa", "punjab", "rajasthan", "sikkim", "tamil nadu",
    "telangana", "tripura", "uttar pradesh", "uttarakhand", "uttaranchal", "west bengal",
    "andaman and nicobar", "chandigarh", "dadra and nagar haveli", "daman and diu", "delhi", "new delhi",
    "jammu and kashmir", "jammu & kashmir", "ladakh", "lakshadweep", "puducherry", "pondicherry",
]
INDIAN_CITIES = [
    "mumbai", "bombay", "pune", "nagpur", "nashik", "thane", "navi mumbai", "aurangabad", "delhi", "noida",
    "greater noida", "gurugram", "gurgaon", "faridabad", "ghaziabad", "bengaluru", "bangalore", "mysuru",
    "mysore", "hubli", "mangaluru", "mangalore", "chennai", "madras", "coimbatore", "madurai", "salem",
    "tiruchirappalli", "trichy", "hosur", "hyderabad", "secunderabad", "warangal", "vijayawada",
    "visakhapatnam", "vizag", "guntur", "tirupati", "kolkata", "calcutta", "howrah", "durgapur", "siliguri",
    "ahmedabad", "surat", "vadodara", "baroda", "rajkot", "gandhinagar", "vapi", "jaipur", "jodhpur",
    "udaipur", "kota", "ajmer", "lucknow", "kanpur", "agra", "varanasi", "allahabad", "prayagraj", "meerut",
    "bareilly", "aligarh", "moradabad", "gorakhpur", "indore", "bhopal", "gwalior", "jabalpur", "patna",
    "gaya", "ranchi", "jamshedpur", "dhanbad", "bhubaneswar", "cuttack", "rourkela", "raipur", "bhilai",
    "chandigarh", "ludhiana", "amritsar", "jalandhar", "mohali", "panchkula", "dehradun", "haridwar",
    "rudrapur", "baddi", "shimla", "solan", "jammu", "srinagar", "guwahati", "shillong", "imphal",
    "agartala", "kochi", "cochin", "thiruvananthapuram", "trivandrum", "kozhikode", "calicut", "thrissur",
    "panaji", "margao", "silvassa", "daman", "puducherry", "sonipat", "panipat", "karnal", "rohtak",
    "hisar", "bhiwadi", "neemrana", "sri city", "sriperumbudur", "manesar", "haldia",
]
_PIN_SPACED_RE = re.compile(r"(?<!\d)([1-9]\d{2})[\s-](\d{3})(?!\d)")


def normalize_pin_spacing(text: str) -> str:
    """'Pune 411 001' -> 'Pune 411001' so the rules.json PIN pattern matches."""
    return _PIN_SPACED_RE.sub(r"\1\2", text)


_NOT_PIN_BEFORE = re.compile(r"(plot|no|khasra|kh|survey|sy|door|house|h|flat|shop|unit|gat|#)\.?\s*[:\-]?\s*$", re.IGNORECASE)


def find_pin_codes(text: str, pattern: str = r"\b[1-9][0-9]{5}\b") -> list[str]:
    """6-digit PIN codes, skipping plot/door numbers ('Plot No.777879-A', 'H.No. 110022/3')."""
    s = normalize_pin_spacing(normalize_text(text))
    out = []
    for m in re.finditer(pattern, s):
        before, after = s[max(0, m.start() - 12):m.start()], s[m.end():m.end() + 2]
        if _NOT_PIN_BEFORE.search(before) or re.match(r"-?[A-Za-z]\b|/\d", after):
            continue
        out.append(m.group(0))
    return out


def find_city_or_state(text: str) -> list[str]:
    s = match_key(text)
    hits = []
    for name in INDIAN_STATES + INDIAN_CITIES:
        if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", s) and name not in hits:
            hits.append(name)
    return hits


def mentions_india(text: str) -> bool:
    s = match_key(text)
    return bool(re.search(r"\bindia\b|\bbharat\b", s)) or bool(find_city_or_state(s)) or bool(find_pin_codes(s))


# --------------------------------------------------------------------------- contacts

DEFAULT_PHONE_PATTERN = r"(\+91[\s-]?)?(1800[\s-]?\d{3}[\s-]?\d{4}|0?\d{2,4}[\s-]?\d{6,8}|[6-9]\d{9})"
DEFAULT_EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"


def find_phones(text: str, pattern: str = DEFAULT_PHONE_PATTERN) -> list[str]:
    s = normalize_text(text)
    out = []
    for m in re.finditer(pattern, s):
        # require 10+ digits so PIN codes and dates are never taken for phone numbers
        if len(re.sub(r"\D", "", m.group(0))) >= 10:
            out.append(m.group(0).strip())
    return out


def find_emails(text: str, pattern: str = DEFAULT_EMAIL_PATTERN) -> list[str]:
    # OCR often inserts spaces around '@' and '.'
    s = re.sub(r"\s*@\s*", "@", normalize_text(text))
    domain_gap = re.compile(r"(@[A-Za-z0-9.-]+?)\s+\.\s*([A-Za-z]{2,})|(@[A-Za-z0-9.-]+?\.)\s+([A-Za-z]{2,})")
    prev = None
    while prev != s:
        prev = s
        s = domain_gap.sub(lambda m: (m.group(1) or m.group(3)).rstrip(".") + "." + (m.group(2) or m.group(4)), s)
    return re.findall(pattern, s)


# --------------------------------------------------------------------------- barcode / language

def ean_checksum_valid(code: str) -> bool:
    digits = re.sub(r"\D", "", code)
    if len(digits) not in (8, 12, 13, 14):
        return False
    body, check = digits[:-1], int(digits[-1])
    total = 0
    for i, ch in enumerate(reversed(body)):
        total += int(ch) * (3 if i % 2 == 0 else 1)
    return (10 - total % 10) % 10 == check


def detect_scripts(text: str) -> dict[str, float]:
    """Share of letters in Latin ('en') and Devanagari ('hi') script."""
    latin = sum(1 for c in text if c.isascii() and c.isalpha())
    deva = sum(1 for c in text if "ऀ" <= c <= "ॿ")
    total = latin + deva
    if total == 0:
        return {}
    return {k: round(v / total, 3) for k, v in (("en", latin), ("hi", deva)) if v}


def detect_languages(text: str, min_letters: int = 20) -> list[str]:
    latin_words = re.findall(r"[A-Za-z]{3,}", text)
    deva_chars = sum(1 for c in text if "ऀ" <= c <= "ॿ")
    langs = []
    if sum(len(w) for w in latin_words) >= min_letters:
        langs.append("en")
    if deva_chars >= min_letters // 2:
        langs.append("hi")
    return langs
