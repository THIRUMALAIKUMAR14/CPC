"""Rule-based extraction: OCR lines -> layout (lines, columns, blocks) -> packet of label fields.

Subfield names match rules.json check_params (manufacturer_name, mrp, consumer_care_phone, ...).
Every candidate value goes through app.extraction.validate: a label word is never a value, and a value
must pass its field validator. An anchor without a valid value yields an 'uncertain' field
("label found, value unreadable"), which the engine reports as OCR_UNCERTAIN, never a garbage value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from app import normalizers as nz
from app.extraction import vocab
from app.extraction.anchors import AnchorHit, anchor_catalog, find_hits, hits_for, remainder
from app.extraction.layout import build_layout
from app.extraction.validate import (
    ADDRESS_TOKEN_RE,
    URL_RE,
    entity_name,
    is_label_word,
    looks_like_entity,
    validate_date,
    validate_mrp,
    validate_quantity,
)
from app.rules_loader import RuleSet
from app.schemas import BatchInfo, Candidate, ExtractedField, ImageEntry, OcrLine, Packet, Row, VisualSignals

COMPANY_RE = re.compile(
    r"\b(pvt\.?\s*ltd\.?|private\s+limited|ltd\.?|limited|llp|industries|inc\.?|corporation|corp\.?|"
    r"enterprises|company|co\.|healthcare|pharma)(?![a-z])",
    re.IGNORECASE,
)
CARE_NAME_RE = re.compile(r"\b(cell|manager|officer|department|dept|executive|team|head|desk|division)\b", re.IGNORECASE)
ABOVE_ADDRESS_RE = re.compile(r"(above|same|aforesaid|following)\s+address|address\s+(given\s+)?above|at\s+the\s+above", re.IGNORECASE)
ADDRESS_HINT_RE = re.compile(
    r"\b(road|rd\.?|street|st\.|lane|nagar|marg|plot|sector|phase|floor|building|bldg|estate|area|midc|gidc|epip|"
    r"district|dist\.?|distt\.?|taluka|tal\.?|tehsil|village|post|p\.?o\.?|near|opp\.?|block|colony|park|complex|"
    r"tower|india)\b",
    re.IGNORECASE,
)
# a block (address, consumer care) never continues into these
STOP_RE = re.compile(
    r"^\s*(composition|ingredients|caution|warning|schedule|dosage|directions|storage|store\b|nutritional|batch|"
    r"mfg\.?\s*lic|keep\s+(out\s+of\s+reach|all)|for\s+external\s+use|net\b|mrp|m\.\s*r\.\s*p)"
    r"|composition|ingredients|schedule\s+h|keep\s+out\s+of\s+reach|for\s+external\s+use|nutritional",
    re.IGNORECASE,
)
DATE_ANCHOR_EXCLUDE_RE = re.compile(r"^(lic|licence|license|lic\.?\s*no|unit|plant|site|by)\b", re.IGNORECASE)
REFER_RE = re.compile(r"\b(refer|see|printed)\s+(on|at|the)?\s*(flap|crimp|bottom|top|base|side|seal|back)\b", re.IGNORECASE)
USP_RE = re.compile(
    r"(?P<cur>₹|rs\.?|inr)?\s*(?P<amt>\d+(?:\.\d+)?)\s*(?:/-)?\s*(?:per|/)\s*(?P<qty>\d+(?:\.\d+)?)?\s*"
    r"(?P<unit>kg|g|gm|gram|ml|l|ltr|litre|liter|cm|m|metre|meter|unit|pc|piece|n|no\.?)(?![a-z])",
    re.IGNORECASE,
)
NOT_FOR_RETAIL_RE = re.compile(r"not\s+for\s+retail\s+sale|for\s+(institutional|industrial)\s+(use|consumers?)\s+only", re.IGNORECASE)
WHOLESALE_RE = re.compile(r"\bwholesale\s+pack(age)?\b|\bnot\s+for\s+retail\s+-?\s*wholesale\b", re.IGNORECASE)
EXPORT_RE = re.compile(r"\b(for\s+export\s+only|export\s+pack(age)?|not\s+for\s+sale\s+in\s+india)\b", re.IGNORECASE)
PROMO_RE = re.compile(r"\b(promotional\s+pack|combo\s+(offer|pack)|buy\s+\d+\s+get\s+\d+|free\s+with)\b", re.IGNORECASE)
MULTI_PRODUCT_RE = re.compile(r"\b(assorted|combo\s+pack|gift\s+pack|variety\s+pack|kit\s+contains)\b", re.IGNORECASE)
MULTI_COMPONENT_RE = re.compile(r"\b(components?|parts?\s+packed\s+separately|packed\s+in\s+\d+\s+(units|boxes|cartons))\b", re.IGNORECASE)
PACK_OF_RE = re.compile(r"\bpack\s+of\s+\d+\b", re.IGNORECASE)
GM_TEXT_RE = re.compile(r"genetically\s+modified", re.IGNORECASE)
RETURNABLE_RE = re.compile(r"\b(returnable\s+bottle|refillable\s+bottle|deposit\s+bottle)\b", re.IGNORECASE)
EAN_ROW_RE = re.compile(r"(?<!\d)(\d{13}|\d{12}|\d{8})(?!\d)")

TOP_REGION_FRACTION = 0.25
MAX_ADDRESS_ROWS = 4
CARE_BLOCK_ROWS = 4
NAME_WINDOW = 3
UNREADABLE = "label found, value unreadable"


# --------------------------------------------------------------------------- rows

def build_rows(lines: list[OcrLine]) -> list[Row]:
    """Rows in reading order for a single photo (kept for callers that only have lines)."""
    return build_layout(lines).rows


def _union(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


# --------------------------------------------------------------------------- helpers

class _Ctx:
    def __init__(self, rows: list[Row], hits: list[AnchorHit], anchor_patterns: list, images: Optional[list[ImageEntry]] = None):
        self.rows = rows
        self.hits = hits
        self.hit_rows = {h.row for h in hits}
        self.anchor_patterns = anchor_patterns
        self.images = images or []

    def row_hits(self, row: int) -> list[AnchorHit]:
        return [h for h in self.hits if h.row == row]

    def field(self, value: Any, rows: list[int], source: str = "anchor", raw: str = "", **kw: Any) -> ExtractedField:
        used = [self.rows[r] for r in sorted(set(rows))]
        line_idx = [i for r in used for i in r.line_indices]
        box = _union([r.bbox for r in used]) if used else None
        poly = [
            [box[0], box[1]],
            [box[2], box[1]],
            [box[2], box[3]],
            [box[0], box[3]],
        ] if box else None

        img_indices = sorted(set(r.image_index for r in used))
        source_imgs: list[str] = []
        if self.images:
            for idx in img_indices:
                if 0 <= idx < len(self.images):
                    iname = self.images[idx].filename or f"image_{idx}"
                    if iname not in source_imgs:
                        source_imgs.append(iname)
        elif img_indices:
            source_imgs = [f"image_{idx}" for idx in img_indices]
        primary_src = source_imgs[0] if source_imgs else None
        img_idx = used[0].image_index if used else 0

        f = ExtractedField(
            value=value,
            raw_text=raw or " | ".join(r.raw_text or r.text for r in used),
            confidence=round(min((r.confidence for r in used), default=0.0), 4),
            line_indices=line_idx,
            bbox=box,
            polygon=poly,
            coordinate_system="original_image",
            source=source,
            source_images=source_imgs,
            primary_source=primary_src,
            image_index=img_idx,
            **kw,
        )
        fixes = [fx for r in used for fx in r.fixes]
        if fixes:
            f.parsed = {**f.parsed, "ocr_fixes": fixes}
        return f

    def uncertain(self, label_rows: list[int], reason: str, seen: str = "") -> ExtractedField:
        f = self.field(seen or None, label_rows, raw=" | ".join(self.rows[r].text for r in label_rows))
        f.state = "uncertain"
        f.reason = reason
        return f

    def text_after(self, hit: AnchorHit) -> str:
        return remainder(self.rows[hit.row].text, hit, self.row_hits(hit.row))

    def following(self, row: int, limit: int, *, same_block: bool = False, group: Optional[str] = None,
                  stop_words: bool = False) -> list[int]:
        """Rows after `row` in the same photo and column (optionally same block), stopping at another
        declaration's anchor or at a stop word."""
        out: list[int] = []
        base = self.rows[row]
        for r in range(row + 1, len(self.rows)):
            nxt = self.rows[r]
            if nxt.image_index != base.image_index or nxt.column != base.column:
                break
            if same_block and nxt.block != base.block:
                break
            if any(h.group != group for h in self.row_hits(r)):
                break
            if stop_words and STOP_RE.search(nxt.text):
                break
            out.append(r)
            if len(out) >= limit:
                break
        return out

    def is_label(self, text: str) -> bool:
        return is_label_word(text, self.anchor_patterns)


def _refer_note(ctx: _Ctx) -> str:
    for row in ctx.rows:
        m = REFER_RE.search(row.text)
        if m:
            return f" The label says '{m.group(0).upper()}': photograph that part of the pack clearly."
    # 'REFER' / 'ON' / 'FLAP' may be read as separate short rows
    words = " ".join(r.text for r in ctx.rows).lower()
    if re.search(r"\brefer\s+on\s+flap\b", words):
        return " The label says 'REFER ON FLAP': photograph that flap clearly."
    return ""


def _address_rows(ctx: _Ctx, start_row: int, first_text: str) -> tuple[str, list[int]]:
    """Address: text after the name plus following rows (same column/block) until a PIN, an anchor or a stop word."""
    parts = [first_text] if first_text else []
    used: list[int] = []
    if nz.find_pin_codes(first_text):
        return first_text, used
    for r in ctx.following(start_row, MAX_ADDRESS_ROWS, same_block=True, stop_words=True):
        txt = ctx.rows[r].text
        if URL_RE.search(txt) or nz.find_emails(txt) or nz.find_phones(txt):
            break
        if not (nz.find_pin_codes(txt) or ADDRESS_HINT_RE.search(txt) or ADDRESS_TOKEN_RE.search(txt)
                or nz.find_city_or_state(txt) or "," in txt or re.search(r"\d", txt)):
            break
        parts.append(txt)
        used.append(r)
        if nz.find_pin_codes(txt):
            break
    return ", ".join(p.strip(" ,") for p in parts if p.strip(" ,")), used


# --------------------------------------------------------------------------- field extractors

def _party(ctx: _Ctx, packet: Packet, group: str, prefix: str) -> None:
    """Name = first entity-like line after the anchor (never address tokens); address = following lines to the PIN."""
    for hit in hits_for(ctx.hits, group):
        cands: list[tuple[str, int]] = []
        rest = ctx.text_after(hit)
        if rest:
            cands.append((rest, hit.row))
        cands += [(ctx.rows[r].text, r) for r in ctx.following(hit.row, NAME_WINDOW, group=group, stop_words=True)]
        name, name_row, after = None, None, ""
        for text, r in cands:  # explicit entity first (Ltd, Pvt, Healthcare, ...)
            if looks_like_entity(text):
                name, name_row = entity_name(text), r
                break
        if not name:
            for text, r in cands[:2]:  # else title-case words before an address token
                n = entity_name(text)
                if n and not ctx.is_label(n):
                    name, name_row = n, r
                    break
        if not name:
            if f"{prefix}_name" not in packet.fields:
                packet.fields[f"{prefix}_name"] = ctx.uncertain([hit.row], f"'{hit.anchor}' found, but no company name next to it.")
            continue
        text = ctx.rows[name_row].text if name_row != hit.row else rest
        if text.startswith(name):
            after = text[len(name):].strip(" ,.-")
        rows_used = sorted({hit.row, name_row})
        packet.fields[f"{prefix}_name"] = ctx.field(name, rows_used)
        address, addr_rows = _address_rows(ctx, name_row, after)
        if address:
            f = ctx.field(address, [name_row] + addr_rows if after else addr_rows)
            f.parsed = {"pin_codes": nz.find_pin_codes(address), "places": nz.find_city_or_state(address)}
            packet.fields[f"{prefix}_address"] = f
        return


def _presumed_manufacturer(ctx: _Ctx, packet: Packet, care_rows: set[int]) -> None:
    """Explanation I to 6(1)(a): a company name and address without qualifying words is the manufacturer's."""
    if packet.get("manufacturer_name") or packet.get("packer_name") or packet.get("importer_name"):
        return
    for row in ctx.rows:
        if row.index in care_rows or row.index in ctx.hit_rows or not looks_like_entity(row.text):
            continue
        name = entity_name(row.text)
        if not name:
            continue
        after = row.text[len(name):].strip(" ,.-") if row.text.startswith(name) else ""
        address, addr_rows = _address_rows(ctx, row.index, after)
        if not address or not (nz.find_pin_codes(address) or nz.find_city_or_state(address)):
            continue
        note = "No 'manufactured by' qualifier; presumed to be the manufacturer (Explanation I to Rule 6(1)(a))."
        packet.fields["manufacturer_name"] = ctx.field(name, [row.index], source="presumed", note=note)
        f = ctx.field(address, [row.index] + addr_rows, source="presumed", note=note)
        f.parsed = {"pin_codes": nz.find_pin_codes(address), "places": nz.find_city_or_state(address)}
        packet.fields["manufacturer_address"] = f
        return


def _country(ctx: _Ctx, packet: Packet) -> None:
    for hit in hits_for(ctx.hits, "country_of_origin"):
        text = ctx.text_after(hit)
        rows = [hit.row]
        if not text:
            nxt = ctx.following(hit.row, 1)
            if nxt:
                text, rows = ctx.rows[nxt[0]].text, [hit.row, nxt[0]]
        m = re.match(r"([A-Za-z][A-Za-z .&'-]{1,40}?)(?=$|[,;|()/]|\s{2}|\s+(?:mfd|mfg|net|mrp|batch|best|exp))", text, re.IGNORECASE)
        if m and m.group(1).strip() and not ctx.is_label(m.group(1)):
            country = m.group(1).strip(" .").title()
            packet.fields["country_of_origin"] = ctx.field(country, rows, parsed={"is_india": country.lower() in ("india", "bharat")})
            return


# --------------------------------------------------------------------------- scored candidates (B5)

W_ANCHOR, W_VALID, W_PROX, W_OCR = 0.35, 0.25, 0.20, 0.20
PROX_SAME_LINE, PROX_NEXT_LINE, PROX_SAME_BLOCK, PROX_ELSEWHERE = 1.0, 0.8, 0.5, 0.2
CONFLICT_MIN_SCORE = 0.6
FLAP_AMOUNT_RE = re.compile(r"^\s*(₹|rs\.?|inr)?\s*\d{1,6}[.,]\d{2}\s*(/-)?\s*$", re.IGNORECASE)


@dataclass
class _Cand:
    text: str
    rows: list[int]
    anchor: float
    valid: bool
    proximity: float
    confidence: float
    parsed: dict[str, Any]
    value: Any = None
    source: str = "anchor"
    reason: str = ""
    uncertain: bool = False

    @property
    def score(self) -> float:
        return round(W_ANCHOR * self.anchor + W_VALID * self.valid + W_PROX * self.proximity
                     + W_OCR * self.confidence, 4)


def _candidates_after(ctx: _Ctx, hit: AnchorHit, n_next: int = 1) -> list[tuple[str, list[int], bool]]:
    """(text, rows, on_anchor_line) candidates for a value: rest of the anchor line, then the next line(s)."""
    out = []
    rest = ctx.text_after(hit)
    if rest:
        out.append((rest, [hit.row], True))
    for r in ctx.following(hit.row, n_next, group=hit.group):
        out.append((ctx.rows[r].text, [hit.row, r], False))
    return out


def _anchored(ctx: _Ctx, hit: AnchorHit, validate) -> list[_Cand]:
    """Candidates around one anchor hit: same line (1.0), next line (0.8), rest of the block (0.5)."""
    out: list[_Cand] = []
    rest = ctx.text_after(hit)
    spots: list[tuple[str, list[int], float]] = []
    if rest:
        spots.append((rest, [hit.row], PROX_SAME_LINE))
    after = ctx.following(hit.row, 3, same_block=True, group=hit.group)
    for k, r in enumerate(after):
        spots.append((ctx.rows[r].text, [hit.row, r], PROX_NEXT_LINE if k == 0 else PROX_SAME_BLOCK))
    for text, rows, prox in spots:
        if ctx.is_label(text):
            continue
        conf = min(ctx.rows[r].confidence for r in rows)
        v = validate(text, prox == PROX_SAME_LINE, conf)
        out.append(_Cand(text, rows, hit.score / 100.0, v.ok, prox, conf, v.parsed, v.value, "anchor", v.reason, v.uncertain))
    return out


def _flap_block(ctx: _Ctx) -> dict[str, list[_Cand]]:
    """Unlabelled batch/date/price stamp (common on flaps and crimps): two dates on one photo are read as
    manufacture (earlier) and expiry (later); a bare price next to them is the MRP when the label points to it."""
    refer = bool(_refer_note(ctx))
    anchor_credit = 0.6 if refer else 0.3
    out: dict[str, list[_Cand]] = {"mfg_date": [], "expiry": [], "mrp": []}
    by_image: dict[int, list[Row]] = {}
    for row in ctx.rows:
        if row.index not in ctx.hit_rows:
            by_image.setdefault(row.image_index, []).append(row)
    for rows in by_image.values():
        dated = []
        for row in rows:
            d = nz.parse_month_year(row.text)
            if d and len(re.findall(r"[A-Za-z]{3,}", row.text)) == 0:  # a bare stamped date, not a sentence
                dated.append((row, d))
        if len(dated) < 2:
            continue
        dated.sort(key=lambda x: (x[1].year, x[1].month))
        (r_mfg, d_mfg), (r_exp, d_exp) = dated[0], dated[-1]
        if (d_exp.year, d_exp.month) <= (d_mfg.year, d_mfg.month):
            continue
        v_mfg = validate_date(r_mfg.text, "mfg")
        v_exp = validate_date(r_exp.text, "expiry", d_mfg.to_dict())
        out["mfg_date"].append(_Cand(r_mfg.text, [r_mfg.index], anchor_credit, v_mfg.ok, PROX_SAME_BLOCK, r_mfg.confidence,
                                     v_mfg.parsed, v_mfg.value, "pattern", "unlabelled stamped date (earliest)"))
        out["expiry"].append(_Cand(r_exp.text, [r_exp.index], anchor_credit, v_exp.ok, PROX_SAME_BLOCK, r_exp.confidence,
                                   v_exp.parsed, v_exp.value, "pattern", "unlabelled stamped date (latest)"))
        for row in rows:
            if FLAP_AMOUNT_RE.match(row.text):
                v = validate_mrp(row.text, refer, row.confidence)
                out["mrp"].append(_Cand(row.text, [row.index], anchor_credit, v.ok, PROX_SAME_BLOCK, row.confidence,
                                        v.parsed, v.value, "pattern", "unlabelled stamped price"))
    return out


def _choose(ctx: _Ctx, packet: Packet, name: str, cands: list[_Cand], anchor_rows: list[int],
            key: Any, extra_parsed: Optional[dict[str, Any]] = None) -> None:
    """Best valid candidate becomes the field (top-3 kept as alternatives); differing valid values are a
    conflict; an anchor without any valid value makes the field 'uncertain'."""
    valid = sorted((c for c in cands if c.valid), key=lambda c: -c.score)
    if valid:
        best = valid[0]
        f = ctx.field(best.value if best.value is not None else best.text, best.rows, source=best.source)
        f.parsed = {**f.parsed, **best.parsed, **(extra_parsed or {})}
        f.score = best.score
        for c in valid:
            cf = ctx.field(c.value if c.value is not None else c.text, c.rows, source=c.source)
            for s in cf.source_images:
                if s not in f.source_images:
                    f.source_images.append(s)
        if best.reason and best.source != "anchor":
            f.note = f"{best.reason[0].upper()}{best.reason[1:]}."
        alts, seen = [], {key(best)}
        for c in valid[1:] + [c for c in cands if not c.valid]:
            k = key(c)
            if k in seen:
                continue
            seen.add(k)
            alts.append({"value": c.value if c.value is not None else c.text, "score": c.score, "valid": c.valid,
                         "source": c.source, "reason": c.reason})
        f.alternatives = alts[:3]
        conflicting = [c for c in valid[1:] if c.score >= CONFLICT_MIN_SCORE and key(c) != key(best)]
        if conflicting and best.score >= CONFLICT_MIN_SCORE:
            f.parsed["conflict"] = [str(best.value or best.text)] + list(dict.fromkeys(str(c.value or c.text) for c in conflicting))
        packet.fields[name] = f
        return
    if anchor_rows:
        reasons = [c.reason for c in cands if c.uncertain and c.reason]
        detail = f" ({'; '.join(dict.fromkeys(reasons))})" if reasons else ""
        f = ctx.uncertain(anchor_rows[:1], f"{UNREADABLE}{detail}.{_refer_note(ctx)}")
        f.parsed = {**(extra_parsed or {})}
        f.alternatives = [{"value": c.text, "score": c.score, "valid": False, "source": c.source, "reason": c.reason}
                          for c in sorted(cands, key=lambda c: -c.score)[:3]]
        packet.fields[name] = f


def _net_quantity(ctx: _Ctx, packet: Packet) -> None:
    def validate(text, _same, _conf):
        return validate_quantity(text)

    cands: list[_Cand] = []
    hits = hits_for(ctx.hits, "net_quantity")
    for hit in hits:
        cands += _anchored(ctx, hit, validate)
    if not any(c.valid for c in cands):
        # no labelled quantity: a short row that is only a quantity ('15 g'), not a price, unit price or nutrition
        for row in ctx.rows:
            if len(row.text) > 25 or re.search(r"\b(per|mrp|rs|usp|protein|fat|energy|carbohydrate|sugar)\b|/|₹|%", row.text, re.IGNORECASE):
                continue
            q = nz.parse_quantity(row.text)
            if q and q.qty_kind in ("mass", "volume"):
                cands.append(_Cand(q.raw, [row.index], 0.5, True, PROX_ELSEWHERE, row.confidence, {"quantity": q.to_dict()},
                                   q.raw, "pattern", "quantity without a Net Wt/Net Qty label"))
    first = hits[0] if hits else None
    best_anchor_row = next((c.rows[0] for c in sorted(cands, key=lambda c: -c.score) if c.valid and c.source == "anchor"), None)
    _choose(ctx, packet, "net_quantity", cands, [first.row] if first else [],
            key=lambda c: (c.parsed.get("quantity") or {}).get("base_value", c.text),
            extra_parsed={"anchor_row": best_anchor_row if best_anchor_row is not None else (first.row if first else None),
                          "anchor": first.anchor if first else None})
    f = packet.fields.get("net_quantity")
    if f is not None and f.state == "found" and f.source == "pattern":
        f.parsed["anchor_row"] = next((r.index for r in ctx.rows if set(r.line_indices) & set(f.line_indices)), None)
        f.note = "No 'Net Wt/Net Qty' anchor; quantity identified by pattern."
    if f is not None and "quantity" not in f.parsed:
        f.parsed["quantity"] = None


def _dates(ctx: _Ctx, packet: Packet) -> None:
    flap = _flap_block(ctx)
    mfg_hits = [h for h in hits_for(ctx.hits, "mfg_date") if not DATE_ANCHOR_EXCLUDE_RE.match(ctx.text_after(h) or "")]
    cands: list[_Cand] = []
    for hit in mfg_hits:
        cands += _anchored(ctx, hit, lambda t, _s, _c: validate_date(t, "mfg"))
    cands += flap["mfg_date"]
    date_key = lambda c: ((c.parsed.get("date") or {}).get("year"), (c.parsed.get("date") or {}).get("month"), c.text if not c.parsed.get("date") else "")  # noqa: E731
    _choose(ctx, packet, "mfg_date", cands, [mfg_hits[0].row] if mfg_hits else [], key=date_key,
            extra_parsed={"anchor": mfg_hits[0].anchor if mfg_hits else None})
    mfg = packet.get("mfg_date")
    mfg_parsed = (mfg.parsed or {}).get("date") if mfg else None

    exp_hits = hits_for(ctx.hits, "best_before_or_use_by")
    by_key: dict[str, list[AnchorHit]] = {}
    for hit in exp_hits:
        key = "use_by" if hit.anchor in ("use by", "use before", "expiry", "exp", "exp. date") else "best_before"
        by_key.setdefault(key, []).append(hit)
    if flap["expiry"] and not by_key:
        by_key["use_by"] = []
    for key, hits in by_key.items():
        cands = []
        for hit in hits:
            cands += _anchored(ctx, hit, lambda t, _s, _c: validate_date(t, "expiry", mfg_parsed))
        if key == "use_by" or "use_by" not in by_key:
            cands += [c for c in flap["expiry"]]
        _choose(ctx, packet, key, cands, [hits[0].row] if hits else [],
                key=lambda c: (str(c.parsed.get("date")), str(c.parsed.get("relative"))),
                extra_parsed={"anchor": hits[0].anchor if hits else None, "date": None, "relative": None}
                if not any(c.valid for c in cands) else {"anchor": hits[0].anchor if hits else None})


def _mrp(ctx: _Ctx, packet: Packet) -> None:
    hits = hits_for(ctx.hits, "mrp")
    cands: list[_Cand] = []
    for hit in hits:
        cands += _anchored(ctx, hit, lambda t, same_line, conf: validate_mrp(t, same_line, conf))
    cands += _flap_block(ctx)["mrp"]
    best_hit_row = hits[0].row if hits else None
    _choose(ctx, packet, "mrp", cands, [best_hit_row] if hits else [],
            key=lambda c: (c.parsed.get("money") or {}).get("amount", c.text))
    f = packet.fields.get("mrp")
    if f is None:
        return
    anchor_row = best_hit_row
    for r in ctx.rows:  # the anchor row of the chosen value, used for the 'inclusive of all taxes' window
        if set(r.line_indices) & set(f.line_indices) and r.index in ctx.hit_rows:
            anchor_row = r.index
            break
    if f.state == "found":
        amounts = [c.parsed["money"]["amount"] for c in cands if c.valid and c.parsed.get("money")]
        context = " ".join(ctx.rows[r].text for r in sorted({anchor_row} | set(
            r.index for r in ctx.rows if set(r.line_indices) & set(f.line_indices))) if r is not None)
        f.parsed = {**f.parsed, "anchor_row": anchor_row, "context": context,
                    "all_amounts": [{"amount": a} for a in dict.fromkeys(amounts)]}
    else:
        f.parsed = {"money": None, "anchor_row": anchor_row, "context": ctx.rows[anchor_row].text if anchor_row is not None else "",
                    "all_amounts": []}


def _strip_care_noise(text: str, phones: list[str], emails: list[str]) -> str:
    for p in phones + emails:
        text = text.replace(p, " ")
    text = URL_RE.sub(" ", text)
    text = re.sub(r"\(?\s*toll\s*free\s*(no\.?|number)?\s*\)?", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(consumer|customer)\s+care\b|\b(ph(one)?|tel|mob(ile)?|e-?mail|no\.?|call|write\s+to\s+us|visit\s+us(\s+at)?|"
                  r"for\s+(complaints|feedback)|contact|helpline)\b[:.]?", " ", text, flags=re.IGNORECASE)
    return nz.normalize_text(text.strip(" ,:-()"))


def _consumer_care(ctx: _Ctx, packet: Packet) -> set[int]:
    care_hits = hits_for(ctx.hits, "consumer_care")
    rows_used: list[int] = []
    for hit in care_hits:
        if hit.row in rows_used:
            continue
        rows_used.append(hit.row)
        for r in ctx.following(hit.row, CARE_BLOCK_ROWS, same_block=True, group="consumer_care", stop_words=True):
            if r not in rows_used:
                rows_used.append(r)
    rows_used.sort()
    block_texts = [ctx.rows[r].text for r in rows_used]
    block = " , ".join(block_texts)

    phones = nz.find_phones(block)
    emails = nz.find_emails(block)
    phone_rows = [r for r in rows_used if nz.find_phones(ctx.rows[r].text)]
    email_rows = [r for r in rows_used if nz.find_emails(ctx.rows[r].text)]
    if not phones:  # a phone printed elsewhere on the label still serves for complaints
        for row in ctx.rows:
            p = nz.find_phones(row.text)
            if p:
                phones, phone_rows = p, [row.index]
                break
    if not emails:
        for row in ctx.rows:
            e = nz.find_emails(row.text)
            if e:
                emails, email_rows = e, [row.index]
                break
    if phones:
        packet.fields["consumer_care_phone"] = ctx.field(phones[0], phone_rows, parsed={"all": phones})
    if emails:
        packet.fields["consumer_care_email"] = ctx.field(emails[0], email_rows, parsed={"all": emails})

    if care_hits:
        for r in rows_used:  # name: an entity, person or department line, never a URL or a fragment
            cleaned = _strip_care_noise(ctx.rows[r].text, phones, emails)
            if len(re.findall(r"[A-Za-z]", cleaned)) < 4:
                continue
            if looks_like_entity(cleaned):
                n = entity_name(cleaned)
            elif CARE_NAME_RE.search(cleaned):
                n = re.split(r",", ctx.rows[r].text)[0].strip(" :-")
            else:
                continue
            if n and not URL_RE.search(n):
                packet.fields["consumer_care_name"] = ctx.field(n, [r])
                break
        addr_rows = [r for r in rows_used if nz.find_pin_codes(ctx.rows[r].text) or nz.find_city_or_state(ctx.rows[r].text)]
        if addr_rows:
            text = ", ".join(_strip_care_noise(ctx.rows[r].text, phones, emails) for r in addr_rows)
            name = packet.fields.get("consumer_care_name")
            if name and name.state == "found" and text.startswith(str(name.value)):
                text = text[len(str(name.value)):].strip(" ,")
            if text:
                packet.fields["consumer_care_address"] = ctx.field(text, addr_rows, parsed={"pin_codes": nz.find_pin_codes(text)})
        elif ABOVE_ADDRESS_RE.search(block) and packet.get("manufacturer_address"):
            ref = packet.fields["manufacturer_address"]
            f = ctx.field(ref.value, rows_used, source="reference")
            f.note = "Consumer care block refers to the address given above."
            packet.fields["consumer_care_address"] = f
            if "consumer_care_name" not in packet.fields and packet.get("manufacturer_name"):
                nf = ctx.field(packet.fields["manufacturer_name"].value, rows_used, source="reference")
                nf.note = "Name taken from the address referred to."
                packet.fields["consumer_care_name"] = nf
    return set(rows_used)


def _website(ctx: _Ctx, packet: Packet) -> None:
    for row in ctx.rows:
        m = URL_RE.search(row.text)
        if m and "@" not in row.text[max(0, m.start() - 1):m.end()]:
            packet.fields["website"] = ctx.field(m.group(0).rstrip(".,;"), [row.index], source="pattern",
                                                 note="Information only; not a declaration required by the rules.")
            return


def _names(ctx: _Ctx, packet: Packet, care_rows: set[int]) -> None:
    for hit in hits_for(ctx.hits, "generic_name"):
        for text, rows, _ in _candidates_after(ctx, hit):
            if text and not ctx.is_label(text):
                packet.fields["generic_name"] = ctx.field(text, rows)
                break
        if packet.get("generic_name"):
            break
    if not packet.get("generic_name"):
        best: Optional[tuple[float, str, Row]] = None
        for row in ctx.rows:
            if row.index in care_rows or COMPANY_RE.search(row.text) or nz.find_pin_codes(row.text):
                continue
            terms = vocab.find_terms(row.text)
            if not terms:
                continue
            term = max(terms, key=lambda t: len(t[0]))
            score = row.height * (1 + len(term[0]) / 20)
            if best is None or score > best[0]:
                best = (score, row.text[term[1]:term[2]], row)
        if best:
            f = ctx.field(best[1].strip(), [best[2].index], source="pattern")
            f.parsed = {"category": vocab.TERM_CATEGORY.get(nz.match_key(best[1]).strip())}
            packet.fields["generic_name"] = f
    if ctx.rows:
        primary = ctx.rows[0].image_index
        pool_rows = [r for r in ctx.rows if r.image_index == primary]
        top = min(r.bbox[1] for r in pool_rows)
        bottom = max(r.bbox[3] for r in pool_rows)
        limit = top + 0.4 * max(bottom - top, 1.0)
        pool = [r for r in pool_rows if r.bbox[1] <= limit and r.index not in ctx.hit_rows
                and re.search(r"[A-Za-z]{3,}", r.text) and not nz.parse_money(r.text) and not nz.parse_quantity(r.text)
                and not ctx.is_label(r.text)]
        if not pool:  # e.g. a primary photo of a side panel: use the tallest text anywhere
            pool = [r for r in ctx.rows if r.index not in ctx.hit_rows and re.search(r"[A-Za-z]{3,}", r.text)
                    and not ctx.is_label(r.text)]
        # a brand repeats across the faces of a packet: short text printed on several photos scores higher
        seen: dict[str, set[int]] = {}
        for r in ctx.rows:
            seen.setdefault(nz.match_key(r.text), set()).add(r.image_index)
        repeated = [r for r in ctx.rows if len(seen[nz.match_key(r.text)]) >= 2 and len(r.text.split()) <= 3
                    and re.search(r"[A-Za-z]{3,}", r.text) and not ctx.is_label(r.text) and r.index not in ctx.hit_rows
                    and not vocab.find_terms(r.text) and not COMPANY_RE.search(r.text)]
        if repeated:
            row = max(repeated, key=lambda r: (len(seen[nz.match_key(r.text)]), r.height))
            f = ctx.field(row.text, [row.index], source="pattern")
            f.note = f"Printed on {len(seen[nz.match_key(row.text)])} photos."
            packet.fields["product_name"] = f
        elif pool:
            row = max(pool, key=lambda r: (r.height, -r.index))
            packet.fields["product_name"] = ctx.field(row.text, [row.index], source="pattern")


def _patterns(ctx: _Ctx, packet: Packet, ruleset: RuleSet, image_height: float, visual: Optional[VisualSignals]) -> None:
    rules = ruleset.by_id
    dim_patterns = rules["R6_1_f"]["check_params"]["patterns"] if "R6_1_f" in rules else []
    for row in ctx.rows:
        for pat in dim_patterns:
            m = re.search(pat, row.text, re.IGNORECASE)
            if m and "dimensions" not in packet.fields:
                packet.fields["dimensions"] = ctx.field(m.group(0), [row.index], source="pattern")
    sheet_patterns = rules["R16"]["check_params"].get("sheet_patterns", []) if "R16" in rules else []
    for row in ctx.rows:
        for pat in sheet_patterns:
            m = re.search(pat, row.text, re.IGNORECASE)
            if m and "sheet_count" not in packet.fields:
                packet.fields["sheet_count"] = ctx.field(m.group(0), [row.index], source="pattern")
    for row in ctx.rows:
        mp = nz.parse_multipack(row.text)
        if mp:
            f = ctx.field(mp.raw, [row.index], source="pattern")
            f.parsed = mp.__dict__.copy()
            packet.fields["multipack_declaration"] = f
            break
    gm_patterns = rules["R6_7"]["check_params"].get("patterns", []) if "R6_7" in rules else [r"\bGM\b"]
    primary = ctx.rows[0].image_index if ctx.rows else 0
    for row in ctx.rows:
        if any(re.search(p, row.text) for p in gm_patterns):
            cy = (row.bbox[1] + row.bbox[3]) / 2
            f = ctx.field("GM", [row.index], source="pattern")
            f.parsed = {"in_top_region": row.image_index == primary and bool(image_height) and cy <= TOP_REGION_FRACTION * image_height}
            packet.fields["gm_marking"] = f
            break
    if visual and visual.barcodes:
        b = visual.barcodes[0]
        packet.fields["barcode"] = ExtractedField(
            value=b.get("data"), raw_text=str(b.get("data")), confidence=0.99, bbox=b.get("bbox"), source="visual",
            parsed={"type": b.get("type"), "backend": visual.barcode_backend, "image_index": b.get("image_index", 0)},
            note="Read by the barcode decoder (check digit verified).",
        )
    else:
        for row in ctx.rows:
            for m in EAN_ROW_RE.finditer(row.text.replace(" ", "")):
                if nz.ean_checksum_valid(m.group(1)):
                    packet.fields["barcode"] = ctx.field(m.group(1), [row.index], source="pattern", parsed={"type": "EAN/UPC (text)"})
                    break
            if "barcode" in packet.fields:
                break


_USP_UNIT = {"gm": "g", "gram": "g", "ltr": "L", "litre": "L", "liter": "L", "l": "L", "metre": "m", "meter": "m",
             "pc": "unit", "piece": "unit", "n": "unit", "no": "unit"}


def parse_unit_sale_price(text: str) -> Optional[dict[str, Any]]:
    """'Unit sale price Rs 0.24/g' -> {'amount': 0.24, 'per_qty': 1.0, 'per_unit': 'g', ...}."""
    m = USP_RE.search(text)
    if not m:
        return None
    unit = m.group("unit").lower().rstrip(".")
    return {
        "raw": m.group(0).strip(),
        "amount": float(m.group("amt")),
        "per_qty": float(m.group("qty")) if m.group("qty") else 1.0,
        "per_unit": _USP_UNIT.get(unit, unit),
        "currency": m.group("cur"),
    }


def _unit_sale_price(ctx: _Ctx, packet: Packet) -> None:
    seen: list[int] = []
    for hit in hits_for(ctx.hits, "unit_sale_price"):
        if hit.row in seen:
            continue
        seen.append(hit.row)
        for r in [hit.row] + ctx.following(hit.row, 1, group="unit_sale_price"):
            parsed = parse_unit_sale_price(ctx.rows[r].text)
            if parsed is None:
                continue
            packet.fields["unit_sale_price"] = ctx.field(parsed.pop("raw"), sorted({hit.row, r}), parsed=parsed)
            return


def _candidates(ctx: _Ctx, packet: Packet, weak: list[AnchorHit], threshold: float) -> None:
    for hit in weak:
        packet.candidates.setdefault(hit.group, []).append(Candidate(
            anchor=hit.anchor, line_index=hit.row, text=ctx.rows[hit.row].text, score=hit.score,
            confidence=ctx.rows[hit.row].confidence,
        ))
    for hit in ctx.hits:
        row = ctx.rows[hit.row]
        if row.confidence < threshold:
            packet.candidates.setdefault(hit.group, []).append(Candidate(
                anchor=hit.anchor, line_index=hit.row, text=row.text, score=hit.score, confidence=row.confidence,
            ))


def _signal(rx: re.Pattern, ctx: _Ctx) -> Any:
    """Matched text and photo for an explicit signal, or False."""
    for row in ctx.rows:
        m = rx.search(row.text)
        if m:
            return {"text": m.group(0), "row_text": row.text, "image_index": row.image_index}
    return False


def _signals(ctx: _Ctx, packet: Packet) -> None:
    name_texts = [(f.value, 3.0) for k in ("generic_name", "product_name") if (f := packet.get(k))]
    packet.signals.update({
        "not_for_retail_sale": _signal(NOT_FOR_RETAIL_RE, ctx),
        "wholesale": _signal(WHOLESALE_RE, ctx),
        "export": _signal(EXPORT_RE, ctx),
        "promotional": bool(PROMO_RE.search(packet.full_text)),
        "multi_product": bool(MULTI_PRODUCT_RE.search(packet.full_text)),
        "multi_component": bool(MULTI_COMPONENT_RE.search(packet.full_text)),
        "pack_of": bool(PACK_OF_RE.search(packet.full_text)),
        "gm_text": bool(GM_TEXT_RE.search(packet.full_text)),
        "returnable_bottle": bool(RETURNABLE_RE.search(packet.full_text)),
        "classifier_texts": name_texts + [(r.text, 1.0) for r in ctx.rows],
    })


def _batch(ctx: _Ctx, packet: Packet) -> Optional[BatchInfo]:
    """Extract Batch/Lot and production information when actually detected."""
    batch_no = None
    lot_no = None
    mfg_date = None
    packing_date = None
    best_before = None
    expiry_date = None
    use_by = None
    source_images: list[str] = []

    def add_sources(row_indices: list[int]):
        for r_idx in row_indices:
            if 0 <= r_idx < len(ctx.rows):
                r = ctx.rows[r_idx]
                if ctx.images and 0 <= r.image_index < len(ctx.images):
                    name = ctx.images[r.image_index].filename
                    if name and name not in source_images:
                        source_images.append(name)
                else:
                    iname = f"image_{r.image_index}"
                    if iname not in source_images:
                        source_images.append(iname)

    mfg_f = packet.get("mfg_date")
    if mfg_f and mfg_f.value:
        mfg_date = str(mfg_f.value)
        for s in mfg_f.source_images:
            if s not in source_images:
                source_images.append(s)

    bb_f = packet.get("best_before")
    if bb_f and bb_f.value:
        best_before = str(bb_f.value)
        for s in bb_f.source_images:
            if s not in source_images:
                source_images.append(s)

    exp_f = packet.get("use_by")
    if exp_f and exp_f.value:
        expiry_date = str(exp_f.value)
        use_by = str(exp_f.value)
        for s in exp_f.source_images:
            if s not in source_images:
                source_images.append(s)

    batch_re = re.compile(
        r"\b(?:batch(?:\s*(?:no\.?|number))?|b\.?\s*no\.?)\s*[:.\-]?\s*([A-Za-z0-9\-\/]+)",
        re.IGNORECASE,
    )
    lot_re = re.compile(
        r"\b(?:lot(?:\s*(?:no\.?|number))?|l\.?\s*no\.?)\s*[:.\-]?\s*([A-Za-z0-9\-\/]+)",
        re.IGNORECASE,
    )
    pkd_re = re.compile(
        r"\b(?:packed(?:\s*date)?|pkd\.?|date\s*of\s*packing)\s*[:.\-]?\s*([A-Za-z0-9\s,\/\-]+)",
        re.IGNORECASE,
    )
    exp_re = re.compile(
        r"\b(?:exp(?:iry)?(?:\s*date)?|use\s*by|use\s*before)\s*[:.\-]?\s*([A-Za-z0-9\s,\/\-]+)",
        re.IGNORECASE,
    )

    for i, row in enumerate(ctx.rows):
        txt = row.text.strip()
        if not batch_no:
            mb = batch_re.search(txt)
            if mb:
                val = mb.group(1).strip()
                if len(val) >= 2 and not is_label_word(val, ctx.anchor_patterns) and val.lower() not in ("no", "number"):
                    batch_no = val
                    add_sources([i])
            elif re.search(r"^(?:batch(?:\s*no\.?)?|b\.?\s*no\.?)\s*[:.\-]?$", txt, re.IGNORECASE):
                nxt = ctx.following(i, 1)
                if nxt:
                    nxt_txt = ctx.rows[nxt[0]].text.strip()
                    if len(nxt_txt) >= 2 and not is_label_word(nxt_txt, ctx.anchor_patterns):
                        batch_no = nxt_txt
                        add_sources([i, nxt[0]])

        if not lot_no:
            ml = lot_re.search(txt)
            if ml:
                val = ml.group(1).strip()
                if len(val) >= 2 and not is_label_word(val, ctx.anchor_patterns) and val.lower() not in ("no", "number"):
                    lot_no = val
                    add_sources([i])

        if not packing_date:
            mp = pkd_re.search(txt)
            if mp:
                val = mp.group(1).strip()
                if len(val) >= 3 and not is_label_word(val, ctx.anchor_patterns):
                    packing_date = val
                    add_sources([i])

        if not expiry_date:
            me = exp_re.search(txt)
            if me:
                val = me.group(1).strip()
                if len(val) >= 3 and not is_label_word(val, ctx.anchor_patterns):
                    expiry_date = val
                    if not use_by:
                        use_by = val
                    add_sources([i])

    rel_status = None
    rel_reason = None
    if mfg_date and (expiry_date or use_by):
        target_exp = expiry_date or use_by
        d_mfg = nz.parse_month_year(mfg_date)
        d_exp = nz.parse_month_year(target_exp)
        if d_mfg and d_exp:
            mfg_tuple = (d_mfg.year, d_mfg.month, getattr(d_mfg, "day", 1) or 1)
            exp_tuple = (d_exp.year, d_exp.month, getattr(d_exp, "day", 1) or 1)
            if exp_tuple > mfg_tuple:
                rel_status = "VALID"
                rel_reason = "Date relationship appears valid"
            else:
                rel_status = "REVIEW_REQUIRED"
                rel_reason = "Expiry date is on or before manufacture date"
        else:
            rel_status = "REVIEW_REQUIRED"
            rel_reason = "Date relationship requires review (dates could not be parsed unambiguously)"

    has_any = any([batch_no, lot_no, mfg_date, packing_date, best_before, expiry_date, use_by])
    if not has_any:
        return None

    info = BatchInfo(
        batch_number=batch_no,
        lot_number=lot_no,
        manufacture_date=mfg_date,
        packing_date=packing_date,
        best_before=best_before,
        expiry_date=expiry_date,
        use_by=use_by,
        date_relationship_status=rel_status,
        date_relationship_reason=rel_reason,
        source_images=source_images,
    )
    packet.batch = info
    return info


# --------------------------------------------------------------------------- entry point

def extract(
    lines: list[OcrLine],
    ruleset: RuleSet,
    *,
    image_height: float = 0.0,
    visual: Optional[VisualSignals] = None,
    conf_threshold: float = 0.80,
    images: Optional[list[ImageEntry]] = None,
) -> Packet:
    layout = build_layout(lines, images)
    rows = layout.rows
    if rows:
        primary = rows[0].image_index
        image_height = layout.sizes.get(primary, (0.0, image_height or 0.0))[1] or image_height
    packet = Packet(lines=layout.lines, rows=rows, full_text="\n".join(r.text for r in rows), image_height=image_height)
    packet.signals["rotations"] = {str(k): v for k, v in layout.rotations.items()}
    strong, weak = find_hits(rows, ruleset)
    ctx = _Ctx(rows, strong, [rx for _, _, rx in anchor_catalog(ruleset)], images=images)

    _party(ctx, packet, "manufacturer_details", "manufacturer")
    _party(ctx, packet, "packer_details", "packer")
    _party(ctx, packet, "importer_details", "importer")
    _country(ctx, packet)
    _net_quantity(ctx, packet)
    _dates(ctx, packet)
    _mrp(ctx, packet)
    care_rows = _consumer_care(ctx, packet)
    _presumed_manufacturer(ctx, packet, care_rows)
    _names(ctx, packet, care_rows)
    _unit_sale_price(ctx, packet)
    _website(ctx, packet)
    _patterns(ctx, packet, ruleset, image_height, visual)
    _batch(ctx, packet)

    langs = nz.detect_languages(packet.full_text)
    if langs:
        conf = round(sum(r.confidence for r in rows) / len(rows), 4) if rows else 0.0
        packet.fields["language_detected"] = ExtractedField(
            value=langs, raw_text=",".join(langs), confidence=conf, source="pattern",
            parsed={"scripts": nz.detect_scripts(packet.full_text)},
        )
    _candidates(ctx, packet, weak, conf_threshold)
    _signals(ctx, packet)
    _default_scores(packet)
    return packet


_SOURCE_EVIDENCE = {  # (anchor credit, proximity) for fields not chosen by _choose
    "anchor": (1.0, PROX_NEXT_LINE), "pattern": (0.5, PROX_SAME_BLOCK), "presumed": (0.5, PROX_SAME_BLOCK),
    "reference": (0.5, PROX_SAME_BLOCK), "visual": (1.0, PROX_SAME_LINE), "llm": (0.3, PROX_ELSEWHERE),
}


def _default_scores(packet: Packet) -> None:
    """Candidate score for every found field (same formula as B5), so calibrated confidence exists for all."""
    for f in packet.fields.values():
        if f.score is not None or f.state != "found":
            continue
        if f.source == "user":
            f.score = 1.0
            continue
        anchor, prox = _SOURCE_EVIDENCE.get(f.source, (0.5, PROX_ELSEWHERE))
        f.score = round(W_ANCHOR * anchor + W_VALID * 1.0 + W_PROX * prox + W_OCR * f.confidence, 4)


def apply_overrides(packet: Packet, overrides: dict[str, str]) -> Packet:
    """User corrections from the UI: re-parse the corrected text for the structured fields."""
    out = packet.model_copy(deep=True)
    for name, text in overrides.items():
        text = (text or "").strip()
        if not text:
            out.fields.pop(name, None)
            continue
        f = ExtractedField(value=text, raw_text=text, confidence=1.0, source="user")
        if name == "net_quantity":
            q = nz.parse_quantity(text)
            f.parsed = {"quantity": q.to_dict() if q else None, "anchor_row": None, "anchor": None}
        elif name == "mrp":
            m = nz.parse_money(text)
            f.parsed = {"money": m.to_dict() if m else None, "anchor_row": None, "context": text, "all_amounts": []}
        elif name == "mfg_date":
            d = nz.parse_month_year(text)
            f.parsed = {"date": d.to_dict() if d else None}
        elif name in ("best_before", "use_by"):
            d = nz.parse_month_year(text)
            f.parsed = {"date": d.to_dict() if d else None, "relative": None if d else nz.parse_relative_period(text)}
        elif name.endswith("_address"):
            f.parsed = {"pin_codes": nz.find_pin_codes(text), "places": nz.find_city_or_state(text)}
        elif name == "language_detected":
            f.value = [x.strip() for x in text.split(",") if x.strip()]
        elif name == "unit_sale_price":
            parsed = parse_unit_sale_price(text)
            if parsed:
                parsed.pop("raw")
                f.parsed = parsed
        elif name == "multipack_declaration":
            mp = nz.parse_multipack(text)
            f.parsed = mp.__dict__.copy() if mp else {}
        out.fields[name] = f
    return out
