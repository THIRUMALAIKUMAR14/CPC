"""PaddleOCR wrapper. All PaddleOCR calls live here, so an API change between paddleocr versions is isolated.

Models are loaded once (process-wide singleton). A PaddleOCR predictor is not thread-safe, so the engine keeps
a small pool of predictors (OCR_WORKERS) and runs the preprocessing variants of 'accurate' mode in parallel,
each on its own predictor.
"""
from __future__ import annotations

import hashlib
import logging
import os
import queue
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

import cv2
import numpy as np

from app.config import get_settings
from app.ocr import enhance
from app.schemas import OcrLine

log = logging.getLogger(__name__)


class OcrBackend(Protocol):
    name: str

    def recognize(self, image: np.ndarray) -> list[tuple[list[list[float]], str, float]]:
        """Return [(polygon [[x, y] x4], text, confidence)] in the coordinates of `image`."""


class PaddleBackend:
    multi_pass = True

    def __init__(self, lang: str, use_gpu: bool, settings=None):
        os.environ.setdefault("FLAGS_call_stack_level", "0")
        import paddleocr  # heavy import, deferred until first use
        from paddleocr import PaddleOCR

        s = settings or get_settings()
        logging.getLogger("ppocr").setLevel(logging.ERROR)
        self._ocr = PaddleOCR(
            use_angle_cls=True, lang=lang, use_gpu=use_gpu, show_log=False,
            det_limit_side_len=s.ocr_det_limit_side_len, det_limit_type=s.ocr_det_limit_type,
            det_db_thresh=s.ocr_det_db_thresh, det_db_box_thresh=s.ocr_det_db_box_thresh,
            det_db_unclip_ratio=s.ocr_det_db_unclip_ratio, use_dilation=s.ocr_use_dilation, drop_score=s.ocr_drop_score,
            # share the CPU between the parallel recognisers instead of oversubscribing it
            cpu_threads=max(2, (os.cpu_count() or 4) // max(1, s.ocr_workers)),
        )
        self.name = f"PaddleOCR {getattr(paddleocr, '__version__', '')}".strip()

    def recognize(self, image: np.ndarray) -> list[tuple[list[list[float]], str, float]]:
        result: Any = self._ocr.ocr(image, cls=True)
        out = []
        for page in result or []:
            for item in page or []:
                poly, (text, conf) = item[0], item[1]
                out.append(([[float(x), float(y)] for x, y in poly], str(text), float(conf)))
        return out

    def detect(self, image: np.ndarray) -> list[np.ndarray]:
        """Text-line polygons (4 x 2) only."""
        boxes, _ = self._ocr.text_detector(image)
        return [np.asarray(b, dtype=np.float32) for b in (boxes if boxes is not None else [])]

    def read_crops(self, crops: list[np.ndarray], classify: bool = True) -> list[tuple[str, float, str]]:
        """Batched recognition of line crops -> (text, confidence, angle '0'/'180'); the angle classifier
        first turns upside-down crops."""
        if not crops:
            return []
        angles = ["0"] * len(crops)
        if classify:
            crops, cls_res, _ = self._ocr.text_classifier(list(crops))
            angles = [str(a) for a, _ in cls_res]
        rec, _ = self._ocr.text_recognizer(list(crops))
        return [(str(t), float(c), a) for (t, c), a in zip(rec, angles)]

    def recognize_crop(self, image: np.ndarray) -> tuple[str, float]:
        """Recognition only (no detection) for one text-line crop."""
        out = self.read_crops([image])
        return (out[0][0], out[0][1]) if out else ("", 0.0)

    @staticmethod
    def crop(image: np.ndarray, poly: np.ndarray) -> np.ndarray:
        """Perspective crop of a text-line polygon (tall crops are turned 90 degrees, as PaddleOCR does)."""
        from paddleocr.tools.infer.utility import get_rotate_crop_image

        return get_rotate_crop_image(image, np.asarray(poly, dtype=np.float32))


@dataclass
class ReadResult:
    lines: list[OcrLine]
    rotation: int = 0
    passes: list[str] = field(default_factory=list)
    duration_ms: int = 0
    ocr_input_width: int = 0
    ocr_input_height: int = 0


def _to_raw(items: list[tuple[list[list[float]], str, float]], variant: str, dx: float = 0, dy: float = 0) -> list[enhance.RawLine]:
    out = []
    for poly, text, conf in items:
        if not text.strip():
            continue
        poly_shifted = [[float(p[0]) + dx, float(p[1]) + dy] for p in poly]
        xs = [p[0] for p in poly_shifted]
        ys = [p[1] for p in poly_shifted]
        out.append(enhance.RawLine([min(xs), min(ys), max(xs), max(ys)], text.strip(), conf, variant, polygon=poly_shifted))
    return out


def _as_lines(raw: list[enhance.RawLine]) -> list[OcrLine]:
    raw = sorted(raw, key=lambda r: ((r.bbox[1] + r.bbox[3]) / 2, r.bbox[0]))
    return [
        OcrLine(
            index=i,
            text=r.text,
            confidence=round(min(max(r.confidence, 0.0), 1.0), 4),
            bbox=[round(v, 1) for v in r.bbox],
            polygon=[[round(p[0], 1), round(p[1], 1)] for p in r.polygon] if r.polygon else [
                [round(r.bbox[0], 1), round(r.bbox[1], 1)],
                [round(r.bbox[2], 1), round(r.bbox[1], 1)],
                [round(r.bbox[2], 1), round(r.bbox[3], 1)],
                [round(r.bbox[0], 1), round(r.bbox[3], 1)],
            ],
            variant=r.variant,
            alternatives=r.alternatives,
        )
        for i, r in enumerate(raw)
    ]


class OcrCache:
    """Thread-safe LRU cache for OCR results on identical image byte content."""

    def __init__(self, maxsize: int = 32):
        self._cache: OrderedDict[str, ReadResult] = OrderedDict()
        self._lock = threading.Lock()
        self._maxsize = maxsize

    def get(self, key: str) -> Optional[ReadResult]:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                val = self._cache[key]
                return ReadResult(
                    lines=[ln.model_copy(deep=True) for ln in val.lines],
                    rotation=val.rotation,
                    passes=list(val.passes),
                    duration_ms=0,
                    ocr_input_width=val.ocr_input_width,
                    ocr_input_height=val.ocr_input_height,
                )
            return None

    def put(self, key: str, result: ReadResult) -> None:
        with self._lock:
            self._cache[key] = ReadResult(
                lines=[ln.model_copy(deep=True) for ln in result.lines],
                rotation=result.rotation,
                passes=list(result.passes),
                duration_ms=result.duration_ms,
                ocr_input_width=result.ocr_input_width,
                ocr_input_height=result.ocr_input_height,
            )
            if len(self._cache) > self._maxsize:
                self._cache.popitem(last=False)


class OcrEngine:
    def __init__(self, backend_factory=None):
        self._backend_factory = backend_factory
        self._backend: Optional[OcrBackend] = None
        self._pool: "queue.Queue[OcrBackend]" = queue.Queue()
        self._pool_size = 0
        self._hindi: Optional[Any] = None
        self._hindi_failed = False
        self._load_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self.error: Optional[str] = None
        self.load_seconds: Optional[float] = None
        self._cache = OcrCache(maxsize=32)

    @property
    def ready(self) -> bool:
        return self._backend is not None

    @property
    def name(self) -> str:
        return self._backend.name if self._backend else "not loaded"

    def _new_backend(self) -> OcrBackend:
        if self._backend_factory:
            return self._backend_factory()
        s = get_settings()
        return PaddleBackend(s.ocr_lang, s.ocr_use_gpu, s)

    def load(self) -> OcrBackend:
        if self._backend is not None:
            return self._backend
        with self._load_lock:
            if self._backend is None:
                started = time.perf_counter()
                try:
                    backend = self._new_backend()
                    self.error = None
                except Exception as exc:  # surfaced through /api/health
                    self.error = f"{type(exc).__name__}: {exc}"
                    log.exception("OCR model failed to load")
                    raise
                self._pool.put(backend)
                self._pool_size = 1
                self._backend = backend
                self.load_seconds = round(time.perf_counter() - started, 2)
                log.info("OCR model loaded in %.1fs", self.load_seconds)
        return self._backend

    def warmup(self) -> None:
        """Pre-warm all configured worker instances and Paddle graphs at startup."""
        backend = self.load()
        s = get_settings()
        workers = max(1, s.ocr_workers)
        self._ensure_pool(workers)
        # Run a tiny dummy inference on pooled workers to ensure C++/Paddle computation graphs are hot
        dummy = np.zeros((64, 64, 3), dtype=np.uint8)
        backends: list[OcrBackend] = []
        while not self._pool.empty():
            backends.append(self._pool.get())
        for b in backends:
            try:
                b.recognize(dummy)
            except Exception as e:
                log.debug("Warmup dummy inference notice: %s", e)
            self._pool.put(b)
        if s.ocr_devanagari == "auto":
            try:
                threading.Thread(target=self._hindi_backend, name="hindi-warmup", daemon=True).start()
            except Exception as e:
                log.debug("Hindi warmup thread notice: %s", e)

    # ------------------------------------------------------------------ single pass (fast mode, tests)

    def run(self, image: np.ndarray, scale: float = 1.0, scale_x: Optional[float] = None, scale_y: Optional[float] = None) -> list[OcrLine]:
        """OCR an image prepared at scale; boxes/polygons are returned in original-image pixels."""
        backend = self.load()
        with self._run_lock:
            raw = backend.recognize(image)
        lines = _to_raw(raw, "original")
        sx = scale_x if scale_x is not None else scale
        sy = scale_y if scale_y is not None else scale
        for ln in lines:
            ln.bbox = [
                ln.bbox[0] / sx,
                ln.bbox[1] / sy,
                ln.bbox[2] / sx,
                ln.bbox[3] / sy,
            ]
            if ln.polygon:
                ln.polygon = [[p[0] / sx, p[1] / sy] for p in ln.polygon]
        return _as_lines(lines)

    # ------------------------------------------------------------------ multi pass (accurate mode)

    def _ensure_pool(self, n: int) -> None:
        with self._load_lock:
            while self._pool_size < n:
                try:
                    self._pool.put(self._new_backend())
                    self._pool_size += 1
                except Exception:  # memory pressure etc.: keep the predictors we have
                    log.warning("Could not create OCR worker %d; continuing with %d", self._pool_size + 1, self._pool_size)
                    break

    def _with_backend(self, fn):
        backend = self._pool.get()
        try:
            return fn(backend)
        finally:
            self._pool.put(backend)

    def _hindi_backend(self):
        if self._hindi is None and not self._hindi_failed:
            with self._load_lock:
                if self._hindi is None and not self._hindi_failed:
                    try:
                        s = get_settings()
                        self._hindi = PaddleBackend("hi", s.ocr_use_gpu, s)
                    except Exception as exc:
                        self._hindi_failed = True
                        log.warning("Devanagari OCR unavailable (%s); Hindi text will not be read", exc)
        return self._hindi

    def read(self, img: np.ndarray, quality=None) -> ReadResult:
        """Read one photo. Returns lines in the photo's own pixel coordinates.

        accurate mode: detect on the original and two variants (union of boxes), then recognise every box on all
        five variants in batches (tall crops are read turned by 90 degrees; the angle classifier fixes 180), keep
        the best reading per box with the others as alternatives, split merged multi-line boxes, drop
        single-variant noise, and add Devanagari lines.
        """
        from app.extraction.layout import detect_rotation
        from app.ocr import preprocess

        s = get_settings()
        cache_key = None
        try:
            cache_key = hashlib.sha256(img.tobytes()).hexdigest()
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached
        except Exception:
            cache_key = None

        backend = self.load()
        started = time.perf_counter()
        if s.ocr_mode != "accurate" or not getattr(backend, "multi_pass", False):
            q = quality or preprocess.assess_quality(img)
            prepared = preprocess.prepare_for_ocr(img, q)
            orig_h, orig_w = img.shape[:2]
            ocr_h, ocr_w = prepared.image.shape[:2]
            sx = ocr_w / float(orig_w)
            sy = ocr_h / float(orig_h)
            lines = self.run(prepared.image, scale_x=sx, scale_y=sy)
            return ReadResult(lines, detect_rotation(lines), ["original"], int((time.perf_counter() - started) * 1000),
                              ocr_input_width=ocr_w, ocr_input_height=ocr_h)

        workers = max(1, s.ocr_workers)
        self._ensure_pool(workers)
        h, w = img.shape[:2]
        up, scale = enhance.upscale_short_side(img, s.ocr_min_short_side)
        ocr_h, ocr_w = up.shape[:2]
        scale_to_ocr_x = ocr_w / float(w)
        scale_to_ocr_y = ocr_h / float(h)
        var = enhance.variants(up)
        passes = list(var)

        # 1. detection: original (tiled when very large) + two variants, union of boxes
        def det(name: str) -> list[np.ndarray]:
            im = var[name]
            if name == "original" and max(im.shape[:2]) > s.ocr_tile_above:
                polys = self._with_backend(lambda b: b.detect(im))
                for tile, dx, dy in enhance.tiles(im):
                    polys += [p + np.array([dx, dy], dtype=np.float32) for p in self._with_backend(lambda b, t=tile: b.detect(t))]
                passes.append("tiled")
                return polys
            return self._with_backend(lambda b: b.detect(im))

        with ThreadPoolExecutor(max_workers=workers) as ex:
            det_results = list(ex.map(det, ["original", "adaptive", "dot_join"]))
        polys: list[np.ndarray] = []
        boxes: list[list[float]] = []
        for group in det_results:
            for p in group:
                b = [float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())]
                if (b[2] - b[0]) < 4 or (b[3] - b[1]) < 4:
                    continue
                if all(enhance._iou(b, o) < 0.5 for o in boxes):
                    polys.append(p)
                    boxes.append(b)

        # 2. recognition, staged: every box on the original + adaptive variants, then the other variants only for
        #    boxes still below 0.95 (most label text is settled by the first two)
        def rec(name: str, idx: list[int]) -> list[tuple[str, float, str]]:
            crops = [PaddleBackend.crop(var[name], polys[i]) for i in idx]
            return self._with_backend(lambda b: b.read_crops(crops))

        empty = ("", 0.0, "0")
        readings: dict[str, list[tuple[str, float, str]]] = {name: [empty] * len(polys) for name in var}
        everyone = list(range(len(polys)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for name, res in zip(("original", "adaptive"), ex.map(lambda n: rec(n, everyone), ("original", "adaptive"))):
                readings[name] = res
            unsure = [i for i in everyone if max(readings["original"][i][1], readings["adaptive"][i][1]) < 0.95]
            if unsure:
                rest = [n for n in var if n not in ("original", "adaptive")]
                for name, res in zip(rest, ex.map(lambda n: rec(n, unsure), rest)):
                    for i, r in zip(unsure, res):
                        readings[name][i] = r

        # Devanagari (B6): the detector is language-agnostic, so the Hindi recogniser re-reads the boxes that the
        # Latin passes could not read well (Hindi words come out as low-confidence Latin garbage)
        hindi_read: dict[int, tuple[str, float, str]] = {}
        if s.ocr_devanagari == "auto" and polys:
            weak = [i for i in everyone
                    if max(readings[n][i][1] for n in var) < 0.8 or len(re.findall(r"[A-Za-z0-9]", max(
                        (readings[n][i] for n in var), key=lambda r: r[1])[0])) < 3]
            hindi = self._hindi_backend() if weak else None
            if hindi is not None:
                try:
                    crops = [PaddleBackend.crop(var["original"], polys[i]) for i in weak]
                    with self._run_lock:
                        hindi_read = dict(zip(weak, hindi.read_crops(crops)))
                except Exception as exc:
                    log.warning("Devanagari pass failed: %s", exc)

        raw: list[enhance.RawLine] = []
        noise: list[enhance.RawLine] = []
        for i, b in enumerate(boxes):
            poly_i = polys[i].tolist() if i < len(polys) else None
            cands = [(name, readings[name][i][0], readings[name][i][1]) for name in var if readings[name][i][0].strip()]
            line = enhance.best_reading(b, cands, polygon=poly_i)
            if i in hindi_read:
                ht, hc, _ = hindi_read[i]
                latin_ok = line is not None and line.confidence >= 0.8 and len(re.findall(r"[A-Za-z0-9]", line.text)) >= 3
                if enhance.devanagari_share(ht) >= 0.5 and hc >= 0.6 and not latin_ok:
                    line = enhance.RawLine(list(b), ht.strip(), hc, "devanagari", polygon=poly_i)
                    if "devanagari" not in passes:
                        passes.append("devanagari")
            if line is not None:
                raw.append(line)
            elif cands:  # unread by most variants: maybe several printed lines merged into one box
                noise.append(enhance.RawLine(list(b), cands[0][1], max(c for _, _, c in cands), "noise", polygon=poly_i))

        # 3. merged multi-line boxes (tight dot-matrix print): split into bands and re-read
        med = enhance.median_height(raw + noise) or 0
        if med:
            gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
            extra = []
            for ln in raw + noise:
                if enhance.needs_split(ln, med):
                    extra += self._with_backend(lambda b, ln=ln: enhance.split_merged_box(gray, ln.bbox, b.recognize_crop))
            if extra:
                passes.append("split")
                raw += [e for e in extra if e.confidence >= 0.6 and len(e.text.strip(" .:-")) >= 2]

        # text direction of sideways photos from the angle classifier: PaddleOCR turns tall crops anticlockwise,
        # so upright results ('0') mean the text was turned clockwise in the photo (90), '180' means 270
        tall = [i for i, b in enumerate(boxes) if (b[3] - b[1]) > 1.5 * (b[2] - b[0])]
        rotation = 0
        if len(tall) >= 3 and len(tall) >= 0.6 * len(boxes):
            upright = sum(1 for i in tall if readings["original"][i][2] == "0")
            rotation = 90 if upright >= len(tall) / 2 else 270
            passes.append(f"rotated:{rotation}")

        merged = enhance.merge_lines([ln for ln in raw if ln.confidence >= s.ocr_drop_score])
        for ln in merged:
            ln.bbox = [
                max(0.0, min(ln.bbox[0] / scale_to_ocr_x, float(w))),
                max(0.0, min(ln.bbox[1] / scale_to_ocr_y, float(h))),
                max(0.0, min(ln.bbox[2] / scale_to_ocr_x, float(w))),
                max(0.0, min(ln.bbox[3] / scale_to_ocr_y, float(h))),
            ]
            if ln.polygon:
                ln.polygon = [
                    [
                        max(0.0, min(float(p[0]) / scale_to_ocr_x, float(w))),
                        max(0.0, min(float(p[1]) / scale_to_ocr_y, float(h))),
                    ]
                    for p in ln.polygon
                ]
            else:
                ln.polygon = [
                    [ln.bbox[0], ln.bbox[1]],
                    [ln.bbox[2], ln.bbox[1]],
                    [ln.bbox[2], ln.bbox[3]],
                    [ln.bbox[0], ln.bbox[3]],
                ]
        lines = _as_lines(merged)
        res = ReadResult(lines, rotation, passes, int((time.perf_counter() - started) * 1000),
                          ocr_input_width=ocr_w, ocr_input_height=ocr_h)
        if cache_key:
            self._cache.put(cache_key, res)
        return res


_engine: Optional[OcrEngine] = None
_engine_lock = threading.Lock()


def get_ocr_engine() -> OcrEngine:
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = OcrEngine()
    return _engine


def set_ocr_engine(engine: Optional[OcrEngine]) -> None:
    """Replace the singleton (tests inject a fake backend)."""
    global _engine
    with _engine_lock:
        _engine = engine
