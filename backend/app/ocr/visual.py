"""Image-level signals: barcodes/QR codes, veg/non-veg colour dots and text contrast.

Barcode backends, in order: pyzbar (needs the zbar DLL / libzbar0), OpenCV's built-in barcode and
QR detectors, none. A missing backend is logged once and never stops the app.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, Optional

import cv2
import numpy as np

from app.schemas import ColourDot, Packet, VisualSignals

log = logging.getLogger(__name__)

TOP_REGION_FRACTION = 0.25

# OpenCV HSV: H 0-179, S/V 0-255
_COLOUR_RANGES = {
    "green": [((35, 80, 50), (85, 255, 255))],
    "red": [((0, 110, 60), (8, 255, 255)), ((170, 110, 60), (179, 255, 255))],
    "brown": [((8, 90, 30), (22, 255, 150))],
}


@lru_cache(maxsize=1)
def barcode_backend() -> str:
    try:
        from pyzbar import pyzbar  # noqa: F401  (import loads the zbar shared library)

        return "pyzbar"
    except Exception as exc:  # ImportError, OSError, FileNotFoundError for a missing DLL
        log.warning("pyzbar unavailable (%s); falling back to OpenCV barcode detection", exc)
    if hasattr(cv2, "barcode") or hasattr(cv2, "QRCodeDetector"):
        return "opencv"
    log.warning("No barcode backend available; barcode detection disabled")
    return "none"


def _bbox_from_points(points: Any) -> Optional[list[float]]:
    if points is None:
        return None
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    if pts.size == 0:
        return None
    return [float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())]


def detect_barcodes(img: np.ndarray) -> tuple[list[dict[str, Any]], str]:
    backend = barcode_backend()
    found: list[dict[str, Any]] = []
    if backend == "pyzbar":
        from pyzbar import pyzbar

        for sym in pyzbar.decode(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)):
            r = sym.rect
            found.append({"data": sym.data.decode("utf-8", "replace"), "type": sym.type,
                          "bbox": [float(r.left), float(r.top), float(r.left + r.width), float(r.top + r.height)]})
        return found, backend
    if backend == "opencv":
        if hasattr(cv2, "barcode"):
            try:
                ok, infos, types, points = cv2.barcode.BarcodeDetector().detectAndDecodeWithType(img)
                if ok:
                    for i, data in enumerate(infos):
                        if data:
                            pts = points[i] if points is not None else None
                            found.append({"data": data, "type": types[i] if types is not None else "BARCODE",
                                          "bbox": _bbox_from_points(pts)})
            except cv2.error as exc:
                log.debug("OpenCV barcode detector failed: %s", exc)
        try:
            data, points, _ = cv2.QRCodeDetector().detectAndDecode(img)
            if data:
                found.append({"data": data, "type": "QRCODE", "bbox": _bbox_from_points(points)})
        except cv2.error as exc:
            log.debug("OpenCV QR detector failed: %s", exc)
    return found, backend


def detect_colour_dots(img: np.ndarray, max_results: int = 3) -> list[ColourDot]:
    """Candidates for the veg (green) / non-veg (red, brown) dot: small, filled, roughly circular blobs."""
    h, w = img.shape[:2]
    area_img = float(h * w)
    hsv = cv2.cvtColor(cv2.GaussianBlur(img, (3, 3), 0), cv2.COLOR_BGR2HSV)
    dots: list[ColourDot] = []
    for colour, ranges in _COLOUR_RANGES.items():
        mask = np.zeros((h, w), np.uint8)
        for lo, hi in ranges:
            mask |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # RETR_LIST: the veg/non-veg dot sits inside a square outline of the same colour
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv2.contourArea(c)
            if not (area_img * 0.00003 <= area <= area_img * 0.01):
                continue
            perimeter = cv2.arcLength(c, True)
            if perimeter == 0:
                continue
            circularity = 4 * np.pi * area / (perimeter * perimeter)
            x, y, bw, bh = cv2.boundingRect(c)
            aspect = bw / bh if bh else 0
            if circularity < 0.72 or not (0.75 <= aspect <= 1.33):
                continue
            fill = area / float(bw * bh)
            cy = y + bh / 2
            dots.append(ColourDot(colour=colour, bbox=[float(x), float(y), float(x + bw), float(y + bh)],
                                  in_top_region=cy <= TOP_REGION_FRACTION * h,
                                  score=round(float(min(1.0, circularity) * min(1.0, fill / 0.785)), 3)))
    dots.sort(key=lambda d: (not d.in_top_region, -d.score))
    return dots[:max_results]


def _relative_luminance(rgb: np.ndarray) -> float:
    c = rgb.astype(float) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2])


def contrast_ratio(img: np.ndarray, bbox: list[float]) -> Optional[float]:
    """WCAG contrast between text (one Otsu class) and background (the other) inside a box."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = [int(round(v)) for v in bbox]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    crop = img[y0:y1, x0:x1]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    fg, bg = crop[mask > 0], crop[mask == 0]
    if len(fg) < 5 or len(bg) < 5:
        return None
    l1 = _relative_luminance(np.median(fg[:, ::-1], axis=0))
    l2 = _relative_luminance(np.median(bg[:, ::-1], axis=0))
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def image_signals(img: np.ndarray) -> VisualSignals:
    """Signals that do not need OCR: barcodes and colour dots."""
    barcodes, backend = detect_barcodes(img)
    return VisualSignals(barcodes=barcodes, barcode_backend=backend, colour_dots=detect_colour_dots(img))


def add_field_measurements(img: np.ndarray, visual: VisualSignals, packet: Packet) -> VisualSignals:
    """Contrast and text height for the MRP and net quantity declarations (Rules 7(2), 9(1)(b))."""
    out = visual.model_copy(deep=True)
    for name in ("mrp", "net_quantity"):
        f = packet.get(name)
        if not f or not f.bbox:
            continue
        ratio = contrast_ratio(img, f.bbox)
        if ratio is not None:
            out.contrast[name] = ratio
        out.text_height_px[name] = round(f.bbox[3] - f.bbox[1], 1)
    return out
