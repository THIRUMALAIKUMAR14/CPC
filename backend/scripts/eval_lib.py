"""Shared helpers for make_gt_templates.py and evaluate.py.

Layout (backend/eval/):
  images/<packet>_<side>.<jpg|jpeg|png|webp>   photos grouped by filename prefix, e.g. biscuit01_front.jpg
  ground_truth/<packet>.json                   expected context, field values and rule statuses
  reports/                                     evaluation output (.json + .md)

Ground truth only counts when "verified": true (set by a person after checking the packet).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

# measurements must be reproducible: no live LLM calls unless ENABLE_LLM is set explicitly in the environment
os.environ.setdefault("ENABLE_LLM", "false")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import normalizers as nz  # noqa: E402

EVAL_DIR = BACKEND_DIR / "eval"
IMAGES_DIR = EVAL_DIR / "images"
GT_DIR = EVAL_DIR / "ground_truth"
REPORTS_DIR = EVAL_DIR / "reports"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
SIDE_ORDER = ["front", "back", "side", "left", "right", "top", "bottom", "other"]

# fields compared in the evaluation (subfield names used by rules.json)
EVAL_FIELDS = [
    "product_name", "generic_name", "net_quantity", "mrp", "unit_sale_price", "mfg_date", "best_before", "use_by",
    "manufacturer_name", "manufacturer_address", "packer_name", "packer_address", "importer_name", "importer_address",
    "country_of_origin", "consumer_care_name", "consumer_care_address", "consumer_care_phone", "consumer_care_email",
    "barcode",
]


def discover_packets(images_dir: Path = IMAGES_DIR) -> dict[str, list[tuple[str, Path]]]:
    """{packet: [(side, path), ...]} with the front photo first."""
    packets: dict[str, list[tuple[str, Path]]] = {}
    for p in sorted(images_dir.glob("*")):
        if p.suffix.lower() not in IMAGE_EXT:
            continue
        packet, _, side = p.stem.partition("_")
        packets.setdefault(packet, []).append((side or "front", p))

    def order(item: tuple[str, Path]) -> tuple[int, str]:
        side = re.sub(r"\d+$", "", item[0].lower())
        return (SIDE_ORDER.index(side) if side in SIDE_ORDER else len(SIDE_ORDER), item[0])

    return {k: sorted(v, key=order) for k, v in packets.items()}


def load_gt(packet: str) -> Optional[dict[str, Any]]:
    p = GT_DIR / f"{packet}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def squash(text: Any) -> str:
    return re.sub(r"[^a-z0-9@]", "", nz.match_key(str(text)))


def normalise(field: str, value: Any) -> Optional[str]:
    """Canonical form for comparing an extracted value with ground truth."""
    if value is None or value == "" or value == []:
        return None
    text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    if field in ("mfg_date", "best_before", "use_by"):
        d = nz.parse_month_year(text)
        if d:
            return f"{d.year:04d}-{d.month:02d}"
        rel = nz.parse_relative_period(text)
        return f"+{rel['months']}m" if rel else squash(text)
    if field == "mrp":
        m = nz.parse_money(text)
        return f"{m.amount:.2f}" if m else squash(text)
    if field == "net_quantity":
        q = nz.parse_quantity(text)
        return f"{q.base_value:g}{q.qty_kind}" if q else squash(text)
    if field == "consumer_care_phone":
        return re.sub(r"\D", "", text)[-10:]
    return squash(text)


def values_match(field: str, predicted: Any, expected: Any) -> bool:
    a, b = normalise(field, predicted), normalise(field, expected)
    if a is None or b is None:
        return a == b
    if field.endswith(("_name", "_address")) or field in ("product_name", "generic_name", "country_of_origin"):
        # names/addresses: accept containment either way (OCR may add or drop a trailing token)
        return a == b or (len(b) >= 4 and b in a) or (len(a) >= 4 and a in b)
    return a == b


def present_in_ocr(field: str, expected: Any, ocr_text: str) -> bool:
    """Is the ground-truth value visible anywhere in the raw OCR text?"""
    if expected is None:
        return False
    hay = squash(ocr_text)
    norm = normalise(field, expected)
    if field in ("mfg_date", "best_before", "use_by", "mrp", "net_quantity"):
        return any(normalise(field, chunk) == norm for chunk in re.split(r"\n", ocr_text) if chunk.strip()) or squash(expected) in hay
    return squash(expected) in hay
