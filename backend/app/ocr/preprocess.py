"""Image decoding, quality assessment and OCR preparation."""
from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.schemas import ImageQuality

MAX_SIDE = 2000
MIN_SIDE_FOR_UPSCALE = 1000
MEASURE_SIDE = 1000  # blur is measured at a fixed scale so the score does not depend on resolution


class ImageDecodeError(ValueError):
    pass


def decode_image(data: bytes) -> np.ndarray:
    """Bytes -> BGR uint8 array, honouring EXIF orientation (phone photos)."""
    if not data:
        raise ImageDecodeError("empty file")
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            rgb = np.asarray(im)
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageDecodeError(f"not a readable image: {exc}") from exc
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _resize_max(img: np.ndarray, side: int) -> np.ndarray:
    h, w = img.shape[:2]
    s = side / max(h, w)
    return cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img


def _print_contrast(gray: np.ndarray) -> float:
    """Luminance range (p5..p95) measured next to edges, where print and background meet.

    A global statistic is dominated by background on labels with sparse print; restricting to
    edge neighbourhoods measures print-vs-background contrast directly. No edges -> 0.
    """
    edges = cv2.Canny(gray, 50, 150)
    if not edges.any():
        return 0.0
    near = cv2.dilate(edges, np.ones((5, 5), np.uint8)) > 0
    p5, p95 = np.percentile(gray[near], [5, 95])
    return float(p95 - p5)


def assess_quality(img: np.ndarray) -> ImageQuality:
    h, w = img.shape[:2]
    gray = cv2.cvtColor(_resize_max(img, MEASURE_SIDE), cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = _print_contrast(gray)
    hsv = cv2.cvtColor(_resize_max(img, MEASURE_SIDE), cv2.COLOR_BGR2HSV)
    # specular glare: a local patch of blown-out, colourless pixels (paper is bright but rarely clipped). More than
    # half the frame clipped is a digital white background (scan, artwork), not glare.
    clipped = float(np.mean((hsv[..., 2] >= 252) & (hsv[..., 1] <= 30)))
    glare = clipped if clipped <= 0.5 else 0.0

    poor, fair = [], []
    if glare > 0.03:
        fair.append("glare")
    if blur < 40:
        poor.append("very blurry")
    elif blur < 100:
        fair.append("slightly blurry")
    # a white label with dark print is bright on average; exposure is only a problem when contrast is lost too
    if brightness < 40 and contrast < 80:
        poor.append("too dark")
    elif brightness < 70 and contrast < 60:
        fair.append("dark")
    if brightness > 235 and contrast < 80:
        poor.append("overexposed")
    elif brightness > 215 and contrast < 60:
        fair.append("washed out")
    if contrast < 40:
        poor.append("very low contrast")
    elif contrast < 80:
        fair.append("low contrast")
    if min(h, w) < 300:
        poor.append("very low resolution")
    elif min(h, w) < 600:
        fair.append("low resolution")
    level = "poor" if poor else ("fair" if fair else "good")
    return ImageQuality(width=w, height=h, blur_score=round(blur, 1), brightness=round(brightness, 1),
                        contrast=round(contrast, 1), glare_fraction=round(glare, 4), quality=level, issues=poor + fair)


def apply_ocr_confidence(quality: ImageQuality, confidences: list[float]) -> ImageQuality:
    """Fold OCR confidence into the quality verdict (a clean-looking image OCR cannot read is not 'good')."""
    q = quality.model_copy()
    if not confidences:
        q.mean_ocr_confidence = None
        if "no text recognised" not in q.issues:
            q.issues.append("no text recognised")
        q.quality = "poor"
        return q
    mean = float(np.mean(confidences))
    q.mean_ocr_confidence = round(mean, 3)
    if mean >= 0.9:
        # text was read clearly: a low blur score only reflects a plain, untextured surface (e.g. a blank face)
        q.issues = [i for i in q.issues if i not in ("very blurry", "slightly blurry", "very low contrast", "low contrast")]
        q.quality = "poor" if any(i in q.issues for i in ("too dark", "overexposed", "very low resolution")) else (
            "fair" if q.issues else "good")
    if mean < 0.6:
        q.issues.append("low OCR confidence")
        q.quality = "poor"
    elif mean < 0.75 and q.quality == "good":
        q.issues.append("moderate OCR confidence")
        q.quality = "fair"
    return q


@dataclass
class Prepared:
    image: np.ndarray
    scale: float  # processed = original * scale


def prepare_for_ocr(img: np.ndarray, quality: ImageQuality) -> Prepared:
    h, w = img.shape[:2]
    longest = max(h, w)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
    elif longest < MIN_SIDE_FOR_UPSCALE:
        scale = min(2.0, MIN_SIDE_FOR_UPSCALE / longest)
    else:
        scale = 1.0
    out = img if scale == 1.0 else cv2.resize(
        img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    if any(i in quality.issues for i in ("low contrast", "very low contrast", "dark", "too dark")):
        lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
        out = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
    return Prepared(image=out, scale=scale)


def encode_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise ImageDecodeError("could not encode image")
    return buf.tobytes()
