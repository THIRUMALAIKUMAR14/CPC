"""Layout reconstruction: OCR boxes -> upright lines -> columns -> blocks, in reading order.

Steps per photo:
  1. Orientation: if most text boxes are tall and narrow, the photo shows text rotated by 90 degrees (a side
     panel photographed sideways). The direction comes from alignment: labels are left-aligned, so after a
     clockwise turn the line starts share one *top* edge, after an anticlockwise turn one *bottom* edge.
     Coordinates are rotated into an upright frame; the reported OCR boxes stay in photo coordinates.
  2. Columns: vertical whitespace channels in the x-projection of all boxes split the photo into columns.
  3. Lines: fragments in the same column whose vertical overlap is >= 50% form one line (left to right).
  4. Blocks: consecutive lines in a column with a vertical gap > 1.5 x line height start a new block.
Reading order: photos in upload order, columns left to right, lines top to bottom.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Optional

from app import normalizers as nz
from app.extraction.ocr_fix import fix_text
from app.schemas import ImageEntry, OcrLine, Row

VERTICAL_RATIO = 1.5      # h > 1.5 w  -> vertical text box
VERTICAL_SHARE = 0.6      # share of text boxes that must be vertical to call the photo rotated
CHANNEL_FACTOR = 1.2      # whitespace channel wider than 1.2 x median line height separates columns
BLOCK_GAP_FACTOR = 1.5
ROW_OVERLAP = 0.5
IMAGE_GAP_PX = 400        # gap between photos on the stacked layout canvas


@dataclass
class Layout:
    lines: list[OcrLine]                      # upright, stacked copies (same indices as the OCR lines)
    rows: list[Row]
    rotations: dict[int, int] = field(default_factory=dict)
    sizes: dict[int, tuple[float, float]] = field(default_factory=dict)  # upright (width, height) per photo


def _mad(values: list[float]) -> float:
    m = median(values)
    return median(abs(v - m) for v in values)


def detect_rotation(lines: list[OcrLine]) -> int:
    """0, 90 (text turned clockwise) or 270 (text turned anticlockwise)."""
    cand = [ln for ln in lines if len(ln.text.strip()) >= 4]
    if len(cand) < 3:
        return 0
    vertical = [ln for ln in cand if (ln.bbox[3] - ln.bbox[1]) > VERTICAL_RATIO * (ln.bbox[2] - ln.bbox[0])]
    if len(vertical) < VERTICAL_SHARE * len(cand):
        return 0
    tops = [ln.bbox[1] for ln in vertical]
    bottoms = [ln.bbox[3] for ln in vertical]
    return 90 if _mad(tops) <= _mad(bottoms) else 270


def rotate_bbox(bbox: list[float], rotation: int, width: float, height: float) -> list[float]:
    """Box in photo coordinates -> box in the upright frame."""
    x0, y0, x1, y1 = bbox
    if rotation == 90:   # text turned clockwise: rotate the frame anticlockwise, (x, y) -> (y, W - x)
        return [y0, width - x1, y1, width - x0]
    if rotation == 270:  # text turned anticlockwise: (x, y) -> (H - y, x)
        return [height - y1, x0, height - y0, x1]
    return list(bbox)


def _columns(lines: list[OcrLine], line_h: float) -> list[tuple[float, float]]:
    """Column x-intervals from whitespace channels in the x-projection."""
    spans = sorted((ln.bbox[0], ln.bbox[2]) for ln in lines)
    cols: list[list[float]] = []
    for x0, x1 in spans:
        if cols and x0 - cols[-1][1] <= CHANNEL_FACTOR * line_h:
            cols[-1][1] = max(cols[-1][1], x1)
        else:
            cols.append([x0, x1])
    return [(a, b) for a, b in cols]


def _column_of(ln: OcrLine, cols: list[tuple[float, float]]) -> int:
    best, best_ov = 0, -1.0
    for i, (a, b) in enumerate(cols):
        ov = min(b, ln.bbox[2]) - max(a, ln.bbox[0])
        if ov > best_ov:
            best, best_ov = i, ov
    return best


def _overlap_ratio(a: list[float], b: list[float]) -> float:
    inter = min(a[3], b[3]) - max(a[1], b[1])
    return inter / max(1.0, min(a[3] - a[1], b[3] - b[1]))


def _union(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def build_layout(lines: list[OcrLine], images: Optional[list[ImageEntry]] = None) -> Layout:
    by_image: dict[int, list[OcrLine]] = {}
    for ln in lines:
        if ln.text.strip():
            by_image.setdefault(ln.image_index, []).append(ln)
    if images:
        order = [im.index for im in images]
        dims = {im.index: (float(im.width), float(im.height)) for im in images}
        known_rot = {im.index: im.text_rotation for im in images if im.text_rotation is not None}
    else:
        order = sorted(by_image)
        dims = {}
        known_rot = {}
    for i in by_image:
        if i not in dims:
            group = by_image[i]
            dims[i] = (max(ln.bbox[2] for ln in group), max(ln.bbox[3] for ln in group))
        if i not in order:
            order.append(i)

    out_lines: list[OcrLine] = []
    rows: list[Row] = []
    rotations: dict[int, int] = {}
    sizes: dict[int, tuple[float, float]] = {}
    y_offset = 0.0
    for img_i in order:
        group = by_image.get(img_i, [])
        w, h = dims.get(img_i, (0.0, 0.0))
        rot = known_rot.get(img_i, detect_rotation(group))
        rotations[img_i] = rot
        uw, uh = (h, w) if rot in (90, 270) else (w, h)
        sizes[img_i] = (uw, uh)
        upright = [ln.model_copy(update={"bbox": rotate_bbox(ln.bbox, rot, w, h)}) for ln in group]
        if upright:
            line_h = median(max(1.0, ln.bbox[3] - ln.bbox[1]) for ln in upright)
            cols = _columns(upright, line_h)
            per_col: dict[int, list[OcrLine]] = {}
            for ln in upright:
                per_col.setdefault(_column_of(ln, cols), []).append(ln)
            for c in sorted(per_col):
                frags = sorted(per_col[c], key=lambda ln: ((ln.bbox[1] + ln.bbox[3]) / 2, ln.bbox[0]))
                merged: list[list[OcrLine]] = []
                for ln in frags:
                    if merged and _overlap_ratio(_union([x.bbox for x in merged[-1]]), ln.bbox) >= ROW_OVERLAP:
                        merged[-1].append(ln)
                    else:
                        merged.append([ln])
                block, prev_bottom = 0, None
                for group_lines in merged:
                    group_lines.sort(key=lambda x: x.bbox[0])
                    box = _union([x.bbox for x in group_lines])
                    hgt = median(max(1.0, x.bbox[3] - x.bbox[1]) for x in group_lines)
                    if prev_bottom is not None and box[1] - prev_bottom > BLOCK_GAP_FACTOR * max(hgt, line_h):
                        block += 1
                    prev_bottom = box[3]
                    raw_text = nz.normalize_text(" ".join(x.text for x in group_lines))
                    text, fixes = fix_text(raw_text)
                    rows.append(Row(
                        index=len(rows),
                        text=text,
                        raw_text=raw_text,
                        fixes=fixes,
                        line_indices=[x.index for x in group_lines],
                        bbox=[box[0], box[1] + y_offset, box[2], box[3] + y_offset],
                        confidence=min(x.confidence for x in group_lines),
                        height=hgt,
                        image_index=img_i,
                        column=c,
                        block=block,
                    ))
        for ln in upright:
            x0, y0, x1, y1 = ln.bbox
            out_lines.append(ln.model_copy(update={"bbox": [x0, y0 + y_offset, x1, y1 + y_offset]}))
        y_offset += uh + IMAGE_GAP_PX
    return Layout(lines=out_lines, rows=rows, rotations=rotations, sizes=sizes)
