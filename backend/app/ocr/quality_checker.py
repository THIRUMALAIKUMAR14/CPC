"""Smart Image Quality Checker service using OpenCV and configurable thresholds."""
from __future__ import annotations

import io
import logging
from typing import Any, Optional
import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings
from app.ocr.preprocess import MEASURE_SIDE, _print_contrast, _resize_max, decode_image

log = logging.getLogger(__name__)


def evaluate_image_quality(img_data: bytes, filename: str = "upload") -> dict[str, Any]:
    """Validate and inspect an image before OCR, producing a comprehensive quality report."""
    settings = get_settings()

    # 1. File Integrity & Decoding
    if not img_data or len(img_data) == 0:
        return {
            "filename": filename,
            "overall_status": "poor",
            "passed": False,
            "can_proceed_with_warning": False,
            "issues": ["empty file"],
            "suggested_action": "The uploaded file is empty. Please select a valid product image.",
            "checks": {
                "file_integrity": {
                    "status": "fail",
                    "message": "Empty file (0 bytes)",
                }
            },
            "metrics": {},
        }

    try:
        with Image.open(io.BytesIO(img_data)) as pil_img:
            pil_img.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return {
            "filename": filename,
            "overall_status": "poor",
            "passed": False,
            "can_proceed_with_warning": False,
            "issues": ["corrupted or unsupported format"],
            "suggested_action": "Unsupported or corrupted image file. Please upload a standard JPEG, PNG, or WebP photo.",
            "checks": {
                "file_integrity": {
                    "status": "fail",
                    "message": f"Cannot decode image: {exc}",
                }
            },
            "metrics": {},
        }

    try:
        bgr = decode_image(img_data)
    except Exception as exc:
        return {
            "filename": filename,
            "overall_status": "poor",
            "passed": False,
            "can_proceed_with_warning": False,
            "issues": ["image decoding failure"],
            "suggested_action": "Unable to read image pixels. Please re-save or convert your image file.",
            "checks": {
                "file_integrity": {
                    "status": "fail",
                    "message": f"Decode error: {exc}",
                }
            },
            "metrics": {},
        }

    h, w = bgr.shape[:2]
    resized_bgr = _resize_max(bgr, MEASURE_SIDE)
    gray = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2HSV)

    # 2. Metrics calculation
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = _print_contrast(gray)

    clipped = float(np.mean((hsv[..., 2] >= 252) & (hsv[..., 1] <= 30)))
    # If over 50% of the image is white, it's digital artwork/white box rather than glare
    glare = clipped if clipped <= 0.50 else 0.0

    # 3. Framing / Cropping heuristic
    # Check if edge content touches the outer 2.5% boundary of the frame
    margin_y = max(2, int(gray.shape[0] * 0.025))
    margin_x = max(2, int(gray.shape[1] * 0.025))
    edges = cv2.Canny(gray, 50, 150)
    top_border_edges = float(np.mean(edges[:margin_y, :] > 0))
    bottom_border_edges = float(np.mean(edges[-margin_y:, :] > 0))
    left_border_edges = float(np.mean(edges[:, :margin_x] > 0))
    right_border_edges = float(np.mean(edges[:, -margin_x:] > 0))

    border_hits = sum([
        top_border_edges > 0.06,
        bottom_border_edges > 0.06,
        left_border_edges > 0.06,
        right_border_edges > 0.06,
    ])
    possible_crop = border_hits >= 2

    # 4. Check Evaluation against Configurable Thresholds
    checks = {}
    issues = []
    actions = []

    # Check 1: Blur
    if blur < settings.quality_blur_poor_thresh:
        checks["blur"] = {
            "status": "fail",
            "score": round(blur, 1),
            "threshold": settings.quality_blur_poor_thresh,
            "message": "Image appears blurry. Retake the photo with the camera held steady.",
        }
        issues.append("blurry image")
        actions.append("Hold camera steady or use tap-to-focus on the label.")
    elif blur < settings.quality_blur_fair_thresh:
        checks["blur"] = {
            "status": "warning",
            "score": round(blur, 1),
            "threshold": settings.quality_blur_fair_thresh,
            "message": "Slight blur detected. Text may still be readable, but sharper focus is recommended.",
        }
        issues.append("slightly blurry")
    else:
        checks["blur"] = {
            "status": "pass",
            "score": round(blur, 1),
            "message": "Focus and sharpness are good.",
        }

    # Check 2: Brightness & Darkness
    if brightness < settings.quality_brightness_dark_thresh and contrast < 80:
        checks["brightness"] = {
            "status": "fail",
            "score": round(brightness, 1),
            "threshold": settings.quality_brightness_dark_thresh,
            "message": "Image is too dark. Improve the lighting.",
        }
        issues.append("too dark")
        actions.append("Increase ambient lighting or enable flash.")
    elif brightness < settings.quality_brightness_fair_dark_thresh and contrast < 60:
        checks["brightness"] = {
            "status": "warning",
            "score": round(brightness, 1),
            "threshold": settings.quality_brightness_fair_dark_thresh,
            "message": "Lighting is dim. Additional illumination recommended for smaller font declarations.",
        }
        issues.append("dim lighting")
    elif brightness > settings.quality_brightness_overexposed_thresh and contrast < 80:
        checks["brightness"] = {
            "status": "fail",
            "score": round(brightness, 1),
            "threshold": settings.quality_brightness_overexposed_thresh,
            "message": "Image is overexposed or washed out. Reduce harsh direct lighting.",
        }
        issues.append("overexposed")
        actions.append("Avoid harsh direct glare or overexposure on print.")
    else:
        checks["brightness"] = {
            "status": "pass",
            "score": round(brightness, 1),
            "message": "Lighting level is balanced.",
        }

    # Check 3: Glare
    if glare > settings.quality_glare_fraction_thresh:
        checks["glare"] = {
            "status": "warning",
            "score": round(glare, 4),
            "threshold": settings.quality_glare_fraction_thresh,
            "message": "Possible glare detected on the label. Angle the package away from direct light reflections.",
        }
        issues.append("possible glare")
        actions.append("Tilt or reposition the packaging to eliminate reflective hot spots.")
    else:
        checks["glare"] = {
            "status": "pass",
            "score": round(glare, 4),
            "message": "No significant specular glare detected.",
        }

    # Check 4: Resolution & Size
    min_dim = min(h, w)
    if min_dim < settings.quality_min_dimension_px:
        checks["resolution"] = {
            "status": "fail",
            "width": w,
            "height": h,
            "threshold": settings.quality_min_dimension_px,
            "message": f"Image resolution is too low ({w}x{h} px). Upload a photo with at least {settings.quality_min_dimension_px}px on the short side.",
        }
        issues.append("very low resolution")
        actions.append("Upload a higher-resolution photo or move closer to the label.")
    elif min_dim < settings.quality_fair_dimension_px:
        checks["resolution"] = {
            "status": "warning",
            "width": w,
            "height": h,
            "threshold": settings.quality_fair_dimension_px,
            "message": f"Moderate resolution ({w}x{h} px). Text recognition is feasible, but high-resolution is preferred.",
        }
        issues.append("low resolution")
    else:
        checks["resolution"] = {
            "status": "pass",
            "width": w,
            "height": h,
            "message": f"Resolution ({w}x{h} px) is sufficient for optical character recognition.",
        }

    # Check 5: Possible Cropping
    if possible_crop:
        checks["framing"] = {
            "status": "warning",
            "message": "The label may be cropped. Capture the complete declaration panel.",
        }
        issues.append("possible cropping")
        actions.append("Ensure the entire label panel and borders are visible inside the photo frame.")
    else:
        checks["framing"] = {
            "status": "pass",
            "message": "Label borders appear adequately framed inside the photo.",
        }

    # 5. Overall Status
    has_fail = any(c.get("status") == "fail" for c in checks.values())
    has_warning = any(c.get("status") == "warning" for c in checks.values())

    if has_fail:
        overall_status = "poor"
        passed = False
        can_proceed_with_warning = True  # user can proceed with warning per requirements
    elif has_warning:
        overall_status = "fair"
        passed = True
        can_proceed_with_warning = True
    else:
        overall_status = "good"
        passed = True
        can_proceed_with_warning = True

    if actions:
        suggested_action = " ".join(actions)
    elif overall_status == "fair":
        suggested_action = "Image quality is acceptable for preliminary OCR processing, though minor lighting or focus improvements may yield higher confidence."
    else:
        suggested_action = "Image quality is acceptable for OCR processing."

    return {
        "filename": filename,
        "overall_status": overall_status,
        "passed": passed,
        "can_proceed_with_warning": can_proceed_with_warning,
        "issues": issues,
        "suggested_action": suggested_action,
        "checks": checks,
        "metrics": {
            "width": w,
            "height": h,
            "blur_score": round(blur, 1),
            "brightness": round(brightness, 1),
            "contrast": round(contrast, 1),
            "glare_fraction": round(glare, 4),
            "border_edge_hits": border_hits,
        },
    }
