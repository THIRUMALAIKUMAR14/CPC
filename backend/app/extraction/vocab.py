"""Commodity vocabulary: generic names, category keywords and schedule matching.

Terms are matched longest-first without overlap, so 'ice cream' (food) wins over 'cream'
(cosmetic) and 'hair oil' (cosmetic) over nothing at all (bare 'oil' is deliberately absent).
"""
from __future__ import annotations

import re
from typing import Any, Optional

from app.normalizers import match_key

# term -> commodity_category (values from rules.json fact_definitions)
TERM_CATEGORY: dict[str, str] = {}


def _add(category: str, *terms: str) -> None:
    for t in terms:
        TERM_CATEGORY[t] = category


_add("food",
     "tea", "green tea", "coffee", "cream biscuits", "glucose biscuits", "instant coffee", "biscuits", "biscuit", "cookies", "atta", "wheat flour",
     "maida", "besan", "rice", "basmati rice", "salt", "iodised salt", "iodized salt", "sugar", "jaggery",
     "edible oil", "cooking oil", "refined oil", "mustard oil", "sunflower oil", "groundnut oil",
     "soyabean oil", "olive oil", "coconut oil", "ghee", "butter", "butter oil", "vanaspati", "milk",
     "milk powder", "curd", "paneer", "cheese", "ice cream", "cream of milk", "fresh cream", "noodles",
     "instant noodles", "pasta", "vermicelli", "juice", "fruit juice", "soft drink", "packaged drinking water",
     "mineral water", "chips", "potato chips", "namkeen", "bhujia", "spices", "masala", "garam masala",
     "chilli powder", "turmeric powder", "coriander powder", "honey", "jam", "ketchup", "tomato ketchup",
     "sauce", "pickle", "chocolate", "chocolates", "candy", "toffee", "cake", "bread", "rusk", "pulses", "dal",
     "toor dal", "moong dal", "poha", "oats", "cornflakes", "muesli", "breakfast cereal", "peanut butter",
     "dry fruits", "almonds", "cashew", "raisins", "sweets", "rasgulla", "gulab jamun", "soup", "baby food",
     "health drink", "energy drink", "squash", "vinegar", "papad", "ready to eat", "snacks",
     "wafers", "mayonnaise", "peanuts", "flakes", "semolina", "suji", "rava", "cocoa", "malt")
_add("cosmetic_toiletry",
     "soap", "toilet soap", "bathing soap", "beauty soap", "shampoo", "conditioner", "toothpaste",
     "tooth paste", "tooth powder", "lotion", "body lotion", "cream", "face cream", "cold cream",
     "moisturiser", "moisturizer", "face wash", "hand wash", "body wash", "shower gel", "deodorant",
     "perfume", "talc", "talcum powder", "hair oil", "hair dye", "hair gel", "lipstick", "kajal",
     "nail polish", "sunscreen", "shaving cream", "aftershave", "mouthwash", "hair colour", "face pack")
_add("drug", "tablets", "capsules", "tablet", "capsule", "ointment", "injection", "schedule h drug",
     "prescription drug", "cough syrup")
_add("medical_device_as_drug", "medical device", "glucometer", "thermometer", "condoms", "blood pressure monitor")
_add("alcohol", "whisky", "whiskey", "beer", "wine", "vodka", "rum", "gin", "brandy", "liquor", "spirit drink")
_add("tobacco", "cigarette", "cigarettes", "tobacco", "gutka", "chewing tobacco", "cigar", "khaini")
_add("bidi", "bidi", "bidis", "beedi", "beedis")
_add("incense_sticks", "incense sticks", "incense", "agarbatti", "agarbattis", "dhoop", "dhoop sticks")
_add("lpg_domestic", "lpg", "lpg cylinder", "liquefied petroleum gas")
_add("textile", "saree", "sari", "bed sheet", "bedsheet", "bed-sheet", "dhoti", "dhoties", "napkins", "napkin",
     "pillow cover", "pillow covers", "towel", "towels", "table cloth", "hemmed fabric", "handkerchief")
_add("sheets", "aluminium foil", "aluminum foil", "facial tissues", "facial tissue", "toilet paper",
     "toilet roll", "waxed paper", "tissue paper", "kitchen towel", "butter paper", "cling film")
_add("container_type", "garbage bags", "garbage bag", "trash bags", "zip lock bags", "paper cups",
     "disposable cups", "paper plates", "disposable plates", "containers", "food containers", "bowls")
_add("cement", "cement", "portland cement", "opc", "ppc cement")
_add("fertilizer", "fertilizer", "fertiliser", "urea", "dap", "npk", "organic manure", "potash")
_add("seeds_certified", "certified seeds", "certified seed", "seeds certified")
_add("general",
     "detergent", "detergent powder", "washing powder", "detergent cake", "detergent bar", "dishwash bar",
     "dish wash", "dishwash liquid", "floor cleaner", "toilet cleaner", "glass cleaner", "phenyl",
     "insecticide", "mosquito repellent", "battery", "batteries", "bulb", "led bulb", "notebook",
     "ball pen", "pens", "pencils", "shoe polish", "engine oil", "lubricant", "diapers", "sanitary napkins",
     "sanitary pads", "cotton", "adhesive", "glue", "candles", "matches", "match box", "toys", "stationery",
     "air freshener", "fabric conditioner", "fabric softener", "bleach", "scrub pad", "paint", "enamel paint")

THIRD_SCHEDULE_TERMS = ("soap", "soaps", "toilet soap", "bathing soap", "beauty soap", "detergent cake",
                        "lotion", "body lotion", "cream", "face cream", "cold cream", "shaving cream", "camphor")
# food uses of 'cream' are excluded because longer food terms win the longest-first match
_THIRD_SCHEDULE_EXCLUDE = ("ice cream", "cream of milk", "fresh cream", "cream biscuits")

FOURTH_SCHEDULE_KEYWORDS: dict[str, list[str]] = {
    "Aerosol Products": ["aerosol", "spray can"],
    "Acids in liquid form": ["hydrochloric acid", "sulphuric acid", "sulfuric acid", "nitric acid", "toilet acid", "liquid acid"],
    "Compressed or liquefied gas (but not liquefied petroleum gas)": ["compressed gas", "oxygen cylinder", "nitrogen gas"],
    "Curd": ["curd", "dahi"],
    "Electric Cables": ["electric cable", "cable"],
    "Electric wire": ["electric wire", "copper wire"],
    "Fencing wire": ["fencing wire", "barbed wire"],
    "Fruits, all kinds": ["fruits", "apples", "bananas", "oranges"],
    "Furnace oil": ["furnace oil"],
    "Non edible vegetable oil": ["non edible oil", "castor oil", "neem oil"],
    "Edible oil, Vanaspati, ghee and butter oil": ["edible oil", "cooking oil", "refined oil", "mustard oil",
                                                   "sunflower oil", "groundnut oil", "soyabean oil", "olive oil",
                                                   "vanaspati", "ghee", "butter oil"],
    "Heavy residual fuel oil": ["residual fuel oil"],
    "Industrial diesel fuel": ["industrial diesel", "diesel"],
    "Honey, malt-extract, golden syrup treacle": ["honey", "malt extract", "golden syrup", "treacle"],
    "Ice cream and other similar frozen products": ["ice cream", "frozen dessert", "kulfi"],
    "Liquid chemicals": ["liquid chemical", "solvent"],
    "Liquefied petroleum gas": ["lpg", "liquefied petroleum gas"],
    "Nails, wood screws": ["nails", "wood screws", "screws"],
    "Paints (other than paste paint or solid paint), varnish, varnish stains, enamels": ["paint", "varnish", "enamel"],
    "Paste paint, solid paint": ["paste paint", "solid paint"],
    "Rasgulla, Gulabjamun and other sweet preparations": ["rasgulla", "gulab jamun", "gulabjamun", "sweets", "mithai"],
    "Ready-made garments": ["t-shirt", "shirt", "trousers", "garment", "kurta", "jeans"],
    "Sauces, all kinds": ["sauce", "ketchup"],
    "Tyres and tubes": ["tyre", "tyres", "inner tube", "tyre tube"],
    "Yarn": ["yarn"],
    "Cosmetics including creams, shampoo, lotions and perfumes": ["cream", "shampoo", "lotion", "perfume", "cosmetic"],
}
DECLARE_IN_TO_KIND = {
    "weight": ["mass"], "volume": ["volume"], "length": ["length"], "number": ["number"],
    "measure": ["volume", "length", "area"], "weight_and_equivalent_volume_at_stated_temperature_and_pressure": ["mass"],
}

_TERMS_SORTED = sorted(TERM_CATEGORY, key=len, reverse=True)


def _term_regex(term: str) -> re.Pattern:
    body = r"[\s\-]*".join(re.escape(tok) for tok in re.split(r"[\s\-]+", term))
    return re.compile(rf"(?<![a-z]){body}(?![a-z])")


_TERM_RX = {t: _term_regex(t) for t in _TERMS_SORTED}


def find_terms(text: str) -> list[tuple[str, int, int]]:
    """Longest-first, non-overlapping vocabulary matches: [(term, start, end)]."""
    s = match_key(text)
    taken: list[tuple[int, int]] = []
    found: list[tuple[str, int, int]] = []
    for term in _TERMS_SORTED:
        for m in _TERM_RX[term].finditer(s):
            if any(m.start() < e and m.end() > b for b, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((term, m.start(), m.end()))
    return sorted(found, key=lambda x: x[1])


def classify(weighted_texts: list[tuple[str, float]]) -> tuple[Optional[str], dict[str, float], list[str]]:
    """Keyword classifier. Returns (category or None if no clear winner, scores, matched terms)."""
    scores: dict[str, float] = {}
    matched: list[str] = []
    for text, weight in weighted_texts:
        for term, _, _ in find_terms(text):
            cat = TERM_CATEGORY[term]
            scores[cat] = scores.get(cat, 0.0) + weight
            if term not in matched:
                matched.append(term)
    if not scores:
        return None, scores, matched
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None, scores, matched
    return ranked[0][0], scores, matched


def is_third_schedule(text: str) -> tuple[bool, Optional[str]]:
    s = match_key(text)
    for ex in _THIRD_SCHEDULE_EXCLUDE:
        s = s.replace(ex, " ")
    for term in sorted(THIRD_SCHEDULE_TERMS, key=len, reverse=True):
        if _term_regex(term).search(s):
            return True, term
    return False, None


def match_fourth_schedule(text: str) -> Optional[str]:
    """Name of the Fourth Schedule entry whose keywords appear in the text (longest keyword wins)."""
    s = match_key(text)
    best: tuple[int, Optional[str]] = (0, None)
    for commodity, kws in FOURTH_SCHEDULE_KEYWORDS.items():
        for kw in kws:
            if len(kw) > best[0] and _term_regex(kw).search(s):
                best = (len(kw), commodity)
    return best[1]


# --------------------------------------------------------------------------- weighted classifier (A2)

# (regex, weight, case_sensitive). Signal weights add up per category; each signal counts at most CAP times.
SIGNALS: dict[str, list[tuple[str, float, bool]]] = {
    "drug": [
        (r"\bschedule\s*[-:]?\s*h1?\b", 4.0, False), (r"\bschedule\s*[-:]?\s*[gx]\b", 4.0, False),
        (r"\bprescription\s+drug\b", 4.0, False), (r"(^|\s)(Rx|℞)(\s|$)", 3.0, True),
        (r"\bregistered\s+medic\w*\s+pract\w*", 3.0, False), (r"\beach\s+(tablet|capsule|ml|5\s*ml|gram|g)\s+contains\b", 3.0, False),
        (r"\bnot\s+to\s+be\s+sold\s+by\s+retail\s+without", 3.0, False),
        (r"\bdosage\b", 1.5, False), (r"\bcomposition\b", 1.0, False),
        (r"\bmfg\.?\s*lic\.?\s*no\b", 1.0, False), (r"\bdrug\s+lic", 2.0, False),
        (r"\bIP\b", 1.0, True), (r"\bBP\b", 0.5, True), (r"\bUSP\b", 0.5, True),
        (r"\b\d+(\.\d+)?\s*%\s*w\s*/\s*[wv]\b|\bw\s*/\s*[wv]\b", 1.0, False),
        (r"\bkeep\s+(all\s+)?medicines?\b", 1.5, False), (r"\bas\s+directed\s+by\s+the\s+physician\b", 2.0, False),
    ],
    "medical_device_as_drug": [
        (r"\bmedical\s+device\b", 4.0, False), (r"\bdevice\b", 1.5, False), (r"\bsyringes?\b", 3.0, False),
        (r"\bcatheters?\b", 3.0, False), (r"\bstents?\b", 3.0, False), (r"\bcondoms?\b", 3.0, False),
        (r"\bglucometer\b", 3.0, False), (r"\btest\s+strips?\b", 3.0, False), (r"\bimplants?\b", 3.0, False),
    ],
    "cosmetic_toiletry": [
        (r"\bcosmetics?\b", 2.0, False), (r"\bfor\s+external\s+use\b", 1.0, False),
    ],
    "food": [
        (r"\bfssai\b", 4.0, False), (r"\bingredients?\b", 2.0, False),
        (r"\bnutrition(al)?\s+(information|facts|value)\b", 4.0, False), (r"\b(non[-\s]?)?veg(etarian)?\s+(symbol|mark)\b", 1.0, False),
        (r"\bbest\s+before\b", 1.0, False), (r"\benergy\s*\(?kcal", 2.0, False),
    ],
}
CAP = 3
STRONG_DRUG = 4.0          # drug score at which device/cosmetic/food product words stop counting
MARGIN_MIN = 0.2
_SIGNAL_RX = {cat: [(re.compile(p, 0 if cs else re.IGNORECASE), w) for p, w, cs in sigs] for cat, sigs in SIGNALS.items()}
# product-noun categories that a strong drug signal overrides (a 'cream' or 'syrup' with Schedule H is a drug)
_SUPPRESSED_BY_DRUG = {"cosmetic_toiletry", "food", "medical_device_as_drug", "general"}


def classify_weighted(weighted_texts: list[tuple[str, float]]) -> dict[str, Any]:
    """Weighted keyword + signal classifier.

    Returns {category (None when unclear), confidence (share of the top category), margin (top - second share),
    scores, evidence: [{category, signal, weight, text}]}.
    """
    scores: dict[str, float] = {}
    evidence: list[dict[str, Any]] = []
    counts: dict[tuple[str, int], int] = {}
    # explicit signals (regulatory wording)
    for text, _weight in weighted_texts:
        for cat, rxs in _SIGNAL_RX.items():
            for i, (rx, w) in enumerate(rxs):
                if rx.search(text) and counts.get((cat, i), 0) < CAP:
                    counts[(cat, i)] = counts.get((cat, i), 0) + 1
                    scores[cat] = scores.get(cat, 0.0) + w
                    evidence.append({"category": cat, "signal": rx.pattern, "weight": w, "text": text[:80]})
    drug_strong = scores.get("drug", 0.0) >= STRONG_DRUG
    # product nouns (soap, biscuits, cement, ...): weight 1, x3 on name lines
    term_scores: dict[str, float] = {}
    for text, weight in weighted_texts:
        for term, _, _ in find_terms(text):
            cat = TERM_CATEGORY[term]
            if drug_strong and cat in _SUPPRESSED_BY_DRUG:
                continue
            term_scores[cat] = term_scores.get(cat, 0.0) + weight
            evidence.append({"category": cat, "signal": term, "weight": weight, "text": text[:80]})
    for cat, v in term_scores.items():
        scores[cat] = scores.get(cat, 0.0) + v
    # device only with explicit device words and no strong drug signal
    if drug_strong:
        scores.pop("medical_device_as_drug", None)
    total = sum(scores.values())
    if not total:
        return {"category": None, "confidence": 0.0, "margin": 0.0, "scores": {}, "evidence": []}
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    p1 = ranked[0][1] / total
    p2 = ranked[1][1] / total if len(ranked) > 1 else 0.0
    margin = round(p1 - p2, 3)
    category = ranked[0][0] if margin >= MARGIN_MIN else None
    return {
        "category": category,
        "top": ranked[0][0],
        "confidence": round(p1, 3),
        "margin": margin,
        "scores": {k: round(v, 2) for k, v in ranked},
        "evidence": [e for e in evidence if e["category"] in (ranked[0][0], ranked[1][0] if len(ranked) > 1 else None)][:12],
    }
