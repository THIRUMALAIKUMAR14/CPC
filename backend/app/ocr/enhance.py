"""Multi-pass OCR capture (B2): preprocessing variants, tiling, rotated passes, merged-line refinement, merging.

All functions here are pure image / geometry helpers; ocr_engine.py runs the recogniser over them.
Boxes are axis-aligned [x0, y0, x1, y1] in the coordinates of the image passed to the recogniser and are
mapped back to the original photo before merging.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import cv2
import numpy as np
from rapidfuzz import fuzz

from app.normalizers import match_key


@dataclass
class RawLine:
    bbox: list[float]
    text: str
    confidence: float
    variant: str
    alternatives: list[dict] = field(default_factory=list)
    polygon: Optional[list[list[float]]] = None


# --------------------------------------------------------------------------- variants

def _ellipse(n: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))


def upscale_short_side(img: np.ndarray, min_short: int, max_long: int = 4000) -> tuple[np.ndarray, float]:
    h, w = img.shape[:2]
    s = max(1.0, min_short / min(h, w))
    s = min(s, max_long / max(h, w)) if max(h, w) * s > max_long else s
    if s == 1.0:
        return img, 1.0
    return cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_CUBIC), s


def variants(img: np.ndarray) -> dict[str, np.ndarray]:
    """(a) original, (b) CLAHE + mild unsharp mask, (c) adaptive threshold, (d) inverted, (e) dot-join for
    dot-matrix print (batch / dates / MRP stamped on flaps)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    sharp = cv2.addWeighted(clahe, 1.5, cv2.GaussianBlur(clahe, (0, 0), 2), -0.5, 0)
    thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    k = max(3, int(round(min(gray.shape) / 220)) | 1)  # ~5-7 px on a 1200 px short side
    dots = cv2.erode(gray, _ellipse(k))
    as_bgr = lambda g: cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)  # noqa: E731
    return {
        "original": img,
        "clahe_sharp": as_bgr(sharp),
        "adaptive": as_bgr(thresh),
        "inverted": as_bgr(255 - gray),
        "dot_join": as_bgr(dots),
    }


def tiles(img: np.ndarray, overlap: float = 0.2) -> list[tuple[np.ndarray, int, int]]:
    """2 x 2 tiles with overlap: [(tile, x_offset, y_offset)]."""
    h, w = img.shape[:2]
    tw, th = int(w * (0.5 + overlap / 2)), int(h * (0.5 + overlap / 2))
    out = []
    for y0 in (0, h - th):
        for x0 in (0, w - tw):
            out.append((img[y0:y0 + th, x0:x0 + tw], x0, y0))
    return out


# --------------------------------------------------------------------------- rotation

def rotate_for_reading(img: np.ndarray, rotation: int) -> np.ndarray:
    """rotation 90 = text turned clockwise in the photo, so turn the photo anticlockwise to read it."""
    if rotation == 90:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if rotation == 270:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    return img


def unrotate_bbox(b: list[float], rotation: int, width: float, height: float) -> list[float]:
    """Box found on the upright (rotated) image -> box in the original photo (width x height)."""
    x0, y0, x1, y1 = b
    if rotation == 90:   # upright (x', y') = (y, W - x)  =>  x = W - y', y = x'
        return [width - y1, x0, width - y0, x1]
    if rotation == 270:  # upright (x', y') = (H - y, x)  =>  x = y', y = H - x'
        return [y0, height - x1, y1, height - x0]
    return list(b)


# --------------------------------------------------------------------------- merged-line refinement

def _deskew_angle(ink: np.ndarray) -> float:
    h, w = ink.shape
    best_a, best_v = 0.0, -1.0
    for a in np.arange(-12, 12.5, 1.0):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        v = float(np.var(cv2.warpAffine(ink, M, (w, h)).sum(axis=1)))
        if v > best_v:
            best_a, best_v = float(a), v
    return best_a


def _bands(ink: np.ndarray, min_h: int) -> list[tuple[int, int]]:
    prof = np.convolve(ink.sum(axis=1) / 255.0, np.ones(5) / 5, mode="same")
    if prof.max() <= 0:
        return []
    on = prof > 0.18 * prof.max()
    out, start = [], None
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_h:
                out.append((start, i))
            start = None
    if start is not None and len(on) - start >= min_h:
        out.append((start, len(on)))
    return out


def split_merged_box(gray: np.ndarray, bbox: list[float], recognize_crop: Callable[[np.ndarray], tuple[str, float]],
                     min_band: int = 12) -> list[RawLine]:
    """A box that holds several printed lines (common with tight dot-matrix print): deskew, cut it into
    ink bands and recognise each band on a few variants. Returns [] when it is a single line."""
    h_img, w_img = gray.shape
    pad = 12
    x0, y0 = max(0, int(bbox[0]) - pad), max(0, int(bbox[1]) - pad)
    x1, y1 = min(w_img, int(bbox[2]) + pad), min(h_img, int(bbox[3]) + pad)
    crop = gray[y0:y1, x0:x1]
    if crop.size == 0 or crop.shape[0] < 2 * min_band:
        return []
    ink = cv2.threshold(cv2.erode(crop, _ellipse(5)), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    angle = _deskew_angle(ink)
    M = cv2.getRotationMatrix2D((crop.shape[1] / 2, crop.shape[0] / 2), angle, 1.0)
    rot = cv2.warpAffine(crop, M, (crop.shape[1], crop.shape[0]), borderValue=int(np.median(crop)))
    rink = cv2.warpAffine(ink, M, (crop.shape[1], crop.shape[0]))
    bands = _bands(rink, min_band)
    if len(bands) < 2:
        return []
    out = []
    for b0, b1 in bands:
        part = rot[max(0, b0 - 6):b1 + 6]
        best = ("", 0.0, "")
        for name, im in (("raw", part), ("dot5", cv2.erode(part, _ellipse(5))), ("dot7", cv2.erode(part, _ellipse(7)))):
            big = cv2.cvtColor(cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), cv2.COLOR_GRAY2BGR)
            text, conf = recognize_crop(big)
            if conf > best[1]:
                best = (text, conf, name)
        if best[0].strip():
            poly = [[float(x0), float(y0 + b0)], [float(x1), float(y0 + b0)], [float(x1), float(y0 + b1)], [float(x0), float(y0 + b1)]]
            out.append(RawLine([float(x0), float(y0 + b0), float(x1), float(y0 + b1)], best[0].strip(), float(best[1]),
                               f"split:{best[2]}", polygon=poly))
    return out


# --------------------------------------------------------------------------- merging

def _iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    area = lambda r: max(1.0, (r[2] - r[0]) * (r[3] - r[1]))  # noqa: E731
    return inter / (area(a) + area(b) - inter)


def _containment(small: list[float], big: list[float]) -> float:
    ix = max(0.0, min(small[2], big[2]) - max(small[0], big[0]))
    iy = max(0.0, min(small[3], big[3]) - max(small[1], big[1]))
    return ix * iy / max(1.0, (small[2] - small[0]) * (small[3] - small[1]))


def _has_content(text: str) -> bool:
    """At least one letter or digit (Latin or Devanagari): '.:. .' is not text."""
    return any(c.isalnum() for c in text)


def _similar(a: str, b: str) -> bool:
    ka, kb = match_key(a).replace(" ", ""), match_key(b).replace(" ", "")
    return bool(ka) and bool(kb) and fuzz.partial_ratio(ka, kb) >= 60


def merge_lines(lines: list[RawLine], iou_min: float = 0.5) -> list[RawLine]:
    """Cluster boxes from all passes (IoU >= 0.5, or a box inside another with similar text); keep the
    highest-confidence text and record the disagreeing texts as alternatives."""
    order = sorted(lines, key=lambda ln: -ln.confidence)
    clusters: list[list[RawLine]] = []
    for ln in order:
        for cl in clusters:
            head = cl[0]
            overlap = max(_containment(ln.bbox, head.bbox), _containment(head.bbox, ln.bbox))
            same_text = match_key(ln.text).replace(" ", "") == match_key(head.text).replace(" ", "")
            if _iou(ln.bbox, head.bbox) >= iou_min or (overlap >= 0.8 and _similar(ln.text, head.text)) or (
                    same_text and overlap >= 0.3):
                cl.append(ln)
                break
        else:
            clusters.append([ln])
    merged: list[RawLine] = []
    for cl in clusters:
        if not _has_content(cl[0].text):
            continue
        best = cl[0]
        alts, seen = [], {match_key(best.text)}
        for other in cl[1:]:
            key = match_key(other.text)
            if key and key not in seen:
                seen.add(key)
                alts.append({"text": other.text, "confidence": round(other.confidence, 4), "variant": other.variant})
        merged.append(RawLine(best.bbox, best.text, best.confidence, best.variant, alts[:3], polygon=best.polygon))
    # a low-confidence box that contains two or more better boxes is a merged multi-line box: drop it
    keep = []
    for ln in merged:
        inner = [o for o in merged if o is not ln and _containment(o.bbox, ln.bbox) >= 0.8 and o.confidence > ln.confidence]
        if len(inner) >= 2:
            continue
        keep.append(ln)
    return keep


def best_reading(bbox: list[float], readings: list[tuple[str, str, float]], polygon: Optional[list[list[float]]] = None) -> Optional[RawLine]:
    """Best of the variant readings of one box; the others become alternatives.

    A box only one variant could read (no second reading agrees, fuzzy >= 80) is noise unless that single
    reading is very confident (>= 0.9) or comes from the original image.
    """
    readings = [r for r in readings if _has_content(r[1])]
    if not readings:
        return None
    readings = sorted(readings, key=lambda r: -r[2])
    name, text, conf = readings[0]
    key = match_key(text).replace(" ", "")
    support = sum(1 for _, t, c in readings if c >= 0.5 and fuzz.ratio(key, match_key(t).replace(" ", "")) >= 80)
    if support < 2 and conf < 0.9 and name != "original":
        return None
    alts, seen = [], {match_key(text)}
    for n, t, c in readings[1:]:
        k = match_key(t)
        if k and k not in seen:
            seen.add(k)
            alts.append({"text": t, "confidence": round(c, 4), "variant": n})
    return RawLine(list(bbox), text.strip(), conf, name, alts[:3], polygon=polygon)


def needs_split(ln: RawLine, median_h: float) -> bool:
    h = ln.bbox[3] - ln.bbox[1]
    return ln.confidence < 0.75 and h > 1.25 * median_h


def devanagari_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if "ऀ" <= c <= "ॿ") / len(letters)


def median_height(lines: list[RawLine]) -> Optional[float]:
    hs = sorted(ln.bbox[3] - ln.bbox[1] for ln in lines)
    return hs[len(hs) // 2] if hs else None
