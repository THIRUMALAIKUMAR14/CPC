"""Draw a synthetic retail label with OpenCV (default: backend/data/samples/synthetic_label.png).

Usage: python scripts/make_synthetic_label.py [output.png]
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT = BACKEND_DIR / "data" / "samples" / "synthetic_label.png"

# (text, font scale, thickness, extra space above in px)
LINES = [
    ("SUPERWASH", 2.6, 6, 0),
    ("Detergent Powder", 1.4, 3, 10),
    ("Net Wt. 500 g", 1.6, 4, 40),
    ("MRP Rs 120.00 (incl. of all taxes)", 1.15, 2, 40),
    ("Unit sale price Rs 0.24/g", 1.0, 2, 8),
    ("Mfg: 05/2026", 1.0, 2, 8),
    ("Mfd by: Clean Home Products Pvt. Ltd.,", 1.0, 2, 30),
    ("Plot 12, MIDC Industrial Area,", 1.0, 2, 4),
    ("Pune 411019, Maharashtra", 1.0, 2, 4),
    ("Consumer Care: Customer Care Manager,", 1.0, 2, 30),
    ("Clean Home Products Pvt. Ltd., Pune 411019", 1.0, 2, 4),
    ("Ph: 1800-123-4567", 1.0, 2, 4),
    ("Email: care@cleanhome.in", 1.0, 2, 4),
]


def make_label(path: Path = DEFAULT_OUT) -> Path:
    img = np.full((1150, 1000, 3), 255, np.uint8)
    cv2.rectangle(img, (15, 15), (985, 1135), (60, 60, 60), 3)
    y = 40
    font = cv2.FONT_HERSHEY_SIMPLEX
    for text, scale, thick, gap in LINES:
        (w, h), base = cv2.getTextSize(text, font, scale, thick)
        y += gap + h
        x = (1000 - w) // 2 if scale >= 1.4 else 60
        cv2.putText(img, text, (x, y), font, scale, (20, 20, 20), thick, cv2.LINE_AA)
        y += base + 18
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), img):
        raise SystemExit(f"could not write {path}")
    return path


if __name__ == "__main__":
    out = make_label(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT)
    print(out)
