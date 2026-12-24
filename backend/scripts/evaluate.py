"""Evaluate the pipeline and write eval/reports/<label>_<time>.{json,md}.

Two suites:
  fixtures  tests/fixtures/*.json: synthetic labels (statuses authored with the tests) and the real-OCR
            regression packets (e.g. dermiford_drug.json). No OCR model needed.
  real      eval/images/<packet>_<side>.jpg run through the full OCR pipeline. Field/rule metrics use only
            ground truth with "verified": true; otherwise the packet is listed as "pending verification".

Metrics: % of ground-truth values present in raw OCR, per-field precision/recall/F1, rule-status accuracy +
confusion matrix, false MISSING, garbage values accepted, confidence calibration, runtime per packet.

Usage (from backend/):  python scripts/evaluate.py --label baseline [--skip-real] [--skip-fixtures]
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from eval_lib import (BACKEND_DIR, EVAL_FIELDS, REPORTS_DIR, discover_packets, load_gt, normalise, present_in_ocr,
                      values_match)

from app import normalizers as nz
from app.extraction.anchors import anchor_catalog
from app.pipeline import ImageInput, analyze_images, run_multi_image_text_pipeline, run_text_pipeline
from app.rules_loader import get_ruleset
from app.schemas import ImageEntry, ImageQuality, OcrLine

FIXTURES_DIR = BACKEND_DIR / "tests" / "fixtures"
STATUSES = ["DETECTED", "MISSING", "REVIEW_REQUIRED", "OCR_UNCERTAIN", "NOT_APPLICABLE"]
CONF_BINS = [(0.0, 0.6), (0.6, 0.8), (0.8, 0.9), (0.9, 1.01)]


# ----------------------------------------------------------------------------- garbage detection

def garbage_fields(packet, ruleset) -> list[str]:
    """Values that are label words or fail their field's basic validator (A3)."""
    anchors = [rx for _, _, rx in anchor_catalog(ruleset)]
    bad = []
    for name, f in packet.fields.items():
        if f.value in (None, "", []) or name in ("language_detected", "product_name", "generic_name", "barcode"):
            continue
        text = str(f.value).strip()
        key = nz.match_key(text).strip(" .:-")
        is_label = any(rx.fullmatch(key) for rx in anchors) or bool(re.fullmatch(r"(batch|lot|b\.?\s*no|date|exp|mfg)\.?\s*(no\.?)?", key))
        invalid = False
        if name in ("mfg_date", "best_before", "use_by"):
            p = f.parsed or {}
            invalid = not (p.get("date") or p.get("relative"))
        elif name == "mrp":
            m = (f.parsed or {}).get("money")
            invalid = not m or not (1 <= m["amount"] <= 1_000_000)
        elif name == "net_quantity":
            invalid = not (f.parsed or {}).get("quantity")
        elif name.endswith("_name"):
            invalid = len(re.findall(r"[A-Za-z]", text)) < 3 or bool(re.search(r"https?://|www\.", text, re.I))
        if (is_label or invalid) and f.source != "user" and getattr(f, "state", None) != "uncertain":
            bad.append(f"{name}={text!r}")
    return bad


# ----------------------------------------------------------------------------- fixtures

def _lines_from_spec(spec: list[Any]) -> list[OcrLine]:
    out, y = [], 10.0
    for i, item in enumerate(spec):
        d = {"text": item} if isinstance(item, str) else dict(item)
        h = float(d.get("h", 26))
        out.append(OcrLine(index=i, text=d["text"], confidence=float(d.get("confidence", 0.97)),
                           bbox=[10.0, y, 10.0 + 14 * len(d["text"]), y + h]))
        y += max(40, h + 14)
    return out


def run_fixtures(rs) -> dict[str, Any]:
    rows, confusion = [], Counter()
    field_ok = field_total = 0
    garbage_total = 0
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        fx = json.loads(path.read_text(encoding="utf-8"))
        started = time.perf_counter()
        if "ocr_lines" in fx:  # real OCR regression packet
            images = [ImageEntry(**{**im, "quality": ImageQuality(**im["quality"])}) for im in fx["images"]]
            lines = [OcrLine(**ln) for ln in fx["ocr_lines"]]
            res = run_multi_image_text_pipeline(rs, lines, images, fx.get("user_facts"))
            checks = regression_checks(fx, res)
            expected: dict[str, str] = {}
            if res.facts.facts.get("commodity_category") == "drug" and "expected_when_drug" in fx:
                expected = {r["id"]: fx["expected_when_drug"]["all_status"] for r in rs.rules}
        else:
            q = {"width": 1000, "height": 800, "blur_score": 300.0, "brightness": 150.0, "contrast": 60.0, "quality": "good"}
            q.update(fx.get("image_quality") or {})
            res = run_text_pipeline(rs, _lines_from_spec(fx["lines"]), fx.get("user_facts"), ImageQuality(**q))
            checks = []
            expected = fx["expected"]
        ms = int((time.perf_counter() - started) * 1000)
        got = {r.rule_id: r.status for r in res.engine.results}
        hits = 0
        for rid, exp in expected.items():
            confusion[(exp, got[rid])] += 1
            hits += exp == got[rid]
        for name, exp in fx.get("expected_fields", {}).items():
            f = res.packet.get(name)
            field_total += 1
            field_ok += bool(f and values_match(name, f.value, exp))
        garbage = garbage_fields(res.packet, rs)
        garbage_total += len(garbage)
        rows.append({
            "fixture": path.stem, "real_ocr": "ocr_lines" in fx, "rules_checked": len(expected), "rules_correct": hits,
            "category": res.facts.facts.get("commodity_category"), "package_type": res.facts.facts.get("package_type"),
            "garbage_values": garbage, "regression_checks": checks, "ms": ms,
        })
    total = sum(r["rules_checked"] for r in rows)
    correct = sum(r["rules_correct"] for r in rows)
    reg = [c for r in rows for c in r["regression_checks"]]
    return {
        "fixtures": len(rows),
        "rule_accuracy": round(correct / total, 4) if total else None,
        "rules_checked": total,
        "confusion": {f"{e} -> {g}": n for (e, g), n in sorted(confusion.items())},
        "field_match": f"{field_ok}/{field_total}",
        "garbage_values_total": garbage_total,
        "regression_checks_passed": f"{sum(c['ok'] for c in reg)}/{len(reg)}",
        "rows": rows,
    }


def regression_checks(fx: dict[str, Any], res) -> list[dict[str, Any]]:
    facts, fields = res.facts.facts, res.packet.fields
    checks = []

    def add(name, ok, got):
        checks.append({"check": name, "ok": bool(ok), "got": got})

    for k, v in fx.get("expected_facts", {}).items():
        add(f"{k} == {v}", facts.get(k) == v, facts.get(k))
    if "expected_category_in" in fx:
        add(f"category in {fx['expected_category_in']}", facts.get("commodity_category") in fx["expected_category_in"],
            facts.get("commodity_category"))
    if facts.get("commodity_category") == "drug" and "expected_when_drug" in fx:
        exp = fx["expected_when_drug"]
        statuses = {r.status for r in res.engine.results}
        add(f"all rules {exp['all_status']} (drug exemption)", statuses == {exp["all_status"]}, sorted(statuses))
        add(f"flag {exp['flag']}", any(g.id == exp["flag"] for g in res.engine.global_flags), [g.id for g in res.engine.global_flags])
    for k, sub in fx.get("expected_field_contains", {}).items():
        v = fields.get(k).value if fields.get(k) else None
        add(f"{k} contains {sub!r}", v is not None and sub.lower() in str(v).lower(), v)
    for k, bad in fx.get("forbidden_field_values", {}).items():
        v = fields.get(k).value if fields.get(k) else None
        add(f"{k} not in {bad}", v is None or str(v).strip() not in bad, v)
    return checks


# ----------------------------------------------------------------------------- real packets

def _warm_up() -> float:
    """Load the OCR models (and worker pool) once, so packet runtimes measure analysis, not model loading."""
    import numpy as np

    from app.ocr.ocr_engine import get_ocr_engine

    started = time.perf_counter()
    eng = get_ocr_engine()
    eng.load()
    img = np.full((240, 640, 3), 255, np.uint8)
    import cv2

    cv2.putText(img, "MRP Rs 50", (20, 140), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
    eng.read(img)
    return round(time.perf_counter() - started, 1)


def run_real(rs) -> dict[str, Any]:
    packets = discover_packets()
    warm_s = _warm_up() if packets else 0.0
    rows = []
    agg = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    confusion, calib = Counter(), []
    present = present_total = 0
    false_missing: list[str] = []
    for packet, photos in packets.items():
        inputs = [ImageInput(p.read_bytes(), p.name, "", side.title()) for side, p in photos]
        started = time.perf_counter()
        report = analyze_images(rs, inputs, persist=False)
        secs = round(time.perf_counter() - started, 2)
        ocr_text = "\n".join(ln.text for ln in report.ocr.lines)
        gt = load_gt(packet)
        verified = bool(gt and gt.get("verified"))
        row = {
            "packet": packet, "photos": len(photos), "seconds": secs, "verified_gt": verified,
            "ocr": [{"side": im.side, "lines": im.line_count, "mean_conf": im.quality.mean_ocr_confidence,
                     "quality": im.quality.quality, "issues": im.quality.issues,
                     "seconds": round(im.ocr_duration_ms / 1000, 1)} for im in report.images],
            "facts": {k: report.facts.facts.get(k) for k in ("package_type", "commodity_category")},
            "counts": report.summary.counts,
            "fields": {k: {"value": f.value, "confidence": f.confidence, "source": f.source}
                       for k, f in report.packet.fields.items() if k in EVAL_FIELDS},
            "garbage_values": garbage_fields(report.packet, rs),
            "confidence": getattr(report.summary, "confidence", None) and report.summary.confidence.model_dump(),
        }
        if verified:
            for name in EVAL_FIELDS:
                exp = gt["fields"].get(name)
                f = report.packet.fields.get(name)
                pred = f.value if f else None
                if exp is not None:
                    present_total += 1
                    present += present_in_ocr(name, exp, ocr_text)
                ok = values_match(name, pred, exp) if (pred is not None and exp is not None) else False
                if pred is not None and exp is not None:
                    agg[name]["tp" if ok else "fp"] += 1
                    if not ok:
                        agg[name]["fn"] += 1
                elif pred is not None:
                    agg[name]["fp"] += 1
                elif exp is not None:
                    agg[name]["fn"] += 1
                if f is not None and exp is not None:
                    calib.append((f.confidence, ok))
            for r in report.results:
                exp = gt["rules"].get(r.rule_id)
                if exp:
                    confusion[(exp, r.status)] += 1
                    if r.status == "MISSING" and exp != "MISSING":
                        false_missing.append(f"{packet}:{r.rule_id} (expected {exp})")
        rows.append(row)

    per_field = {}
    for name, c in agg.items():
        p = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else None
        rcl = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else None
        f1 = 2 * p * rcl / (p + rcl) if p and rcl else (0.0 if p is not None and rcl is not None else None)
        per_field[name] = {**c, "precision": p and round(p, 3), "recall": rcl and round(rcl, 3), "f1": f1 and round(f1, 3)}
    total_rules = sum(confusion.values())
    return {
        "packets": len(rows),
        "verified_packets": sum(r["verified_gt"] for r in rows),
        "gt_values_in_raw_ocr": f"{present}/{present_total}" if present_total else None,
        "per_field": per_field,
        "rule_accuracy": round(sum(n for (e, g), n in confusion.items() if e == g) / total_rules, 4) if total_rules else None,
        "confusion": {f"{e} -> {g}": n for (e, g), n in sorted(confusion.items())},
        "false_missing": false_missing,
        "calibration": calibration(calib),
        "mean_seconds_per_packet": round(statistics.mean(r["seconds"] for r in rows), 2) if rows else None,
        "model_load_seconds": warm_s,
        "rows": rows,
    }


def calibration(samples: list[tuple[float, bool]]) -> list[dict[str, Any]]:
    out = []
    for lo, hi in CONF_BINS:
        b = [(c, ok) for c, ok in samples if lo <= c < hi]
        if b:
            out.append({"bin": f"{lo:.1f}-{min(hi, 1.0):.1f}", "n": len(b), "mean_confidence": round(statistics.mean(c for c, _ in b), 3),
                        "accuracy": round(sum(ok for _, ok in b) / len(b), 3)})
    return out


# ----------------------------------------------------------------------------- output

def to_markdown(rep: dict[str, Any]) -> str:
    L = [f"# Evaluation: {rep['label']}", "", f"- run at {rep['at']} · rules {rep['rules_version']}", ""]
    fx = rep.get("fixtures")
    if fx:
        L += ["## Fixtures (synthetic labels + real-OCR regression packets)", "",
              "| metric | value |", "|---|---|",
              f"| fixtures | {fx['fixtures']} |",
              f"| rule-status accuracy | {fx['rule_accuracy']} ({fx['rules_checked']} expectations) |",
              f"| expected field values matched | {fx['field_match']} |",
              f"| garbage values accepted | {fx['garbage_values_total']} |",
              f"| regression checks passed | {fx['regression_checks_passed']} |", ""]
        for r in fx["rows"]:
            if r["real_ocr"]:
                L += [f"### {r['fixture']} (real OCR)", "",
                      f"- category `{r['category']}`, package `{r['package_type']}`, rules {r['rules_correct']}/{r['rules_checked']}",
                      f"- garbage values: {', '.join(r['garbage_values']) or 'none'}", "", "| check | ok | got |", "|---|---|---|"]
                L += [f"| {c['check']} | {'✅' if c['ok'] else '❌'} | `{c['got']}` |" for c in r["regression_checks"]]
                L.append("")
        bad = [r for r in fx["rows"] if not r["real_ocr"] and r["rules_correct"] != r["rules_checked"]]
        if bad:
            L += ["Fixtures with status mismatches: " + ", ".join(f"{r['fixture']} ({r['rules_correct']}/{r['rules_checked']})" for r in bad), ""]
    real = rep.get("real")
    if real:
        L += ["## Real photos (eval/images)", "",
              f"- packets: {real['packets']}, with verified ground truth: {real['verified_packets']}",
              f"- mean runtime per packet: {real['mean_seconds_per_packet']} s (models already loaded; one-time load "
              f"{real.get('model_load_seconds')} s)"]
        if not real["verified_packets"]:
            L.append("- **Field and rule metrics pending: no ground truth is verified yet.**")
        else:
            L += [f"- ground-truth values present in raw OCR: {real['gt_values_in_raw_ocr']}",
                  f"- rule-status accuracy: {real['rule_accuracy']}", f"- false MISSING: {real['false_missing'] or 'none'}"]
        L.append("")
        for r in real["rows"]:
            L += [f"### {r['packet']} ({r['photos']} photos, {r['seconds']} s, ground truth {'verified' if r['verified_gt'] else 'pending'})", "",
                  "| photo | lines | mean conf | quality | OCR s |", "|---|---|---|---|---|"]
            L += [f"| {o['side']} | {o['lines']} | {o['mean_conf']} | {o['quality']} {', '.join(o['issues'])} | {o.get('seconds')} |" for o in r["ocr"]]
            L += ["", f"- facts: {r['facts']}", f"- counts: {r['counts']}",
                  f"- garbage values: {', '.join(r['garbage_values']) or 'none'}"]
            if r.get("confidence"):
                c = r["confidence"]
                L.append(f"- screening confidence: {c['overall']} ({c['band']}), components {c['components']}")
            L += ["", "| field | value | conf | source |", "|---|---|---|---|"]
            L += [f"| {k} | `{str(v['value'])[:60]}` | {v['confidence']} | {v['source']} |" for k, v in r["fields"].items()]
            L.append("")
        if real["per_field"]:
            L += ["| field | P | R | F1 |", "|---|---|---|---|"]
            L += [f"| {k} | {v['precision']} | {v['recall']} | {v['f1']} |" for k, v in sorted(real["per_field"].items())]
            L.append("")
        if real["calibration"]:
            L += ["Calibration (field confidence vs accuracy):", "", "| bin | n | mean conf | accuracy |", "|---|---|---|---|"]
            L += [f"| {b['bin']} | {b['n']} | {b['mean_confidence']} | {b['accuracy']} |" for b in real["calibration"]]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="run")
    ap.add_argument("--skip-real", action="store_true")
    ap.add_argument("--skip-fixtures", action="store_true")
    args = ap.parse_args()
    rs = get_ruleset()
    rep: dict[str, Any] = {"label": args.label, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           "rules_version": rs.rules_version}
    if not args.skip_fixtures:
        rep["fixtures"] = run_fixtures(rs)
    if not args.skip_real:
        rep["real"] = run_real(rs)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"{args.label}_{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    (REPORTS_DIR / f"{stem}.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    md = to_markdown(rep)
    (REPORTS_DIR / f"{stem}.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"saved eval/reports/{stem}.json and .md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
