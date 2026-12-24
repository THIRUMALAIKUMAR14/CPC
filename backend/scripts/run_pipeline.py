"""Run the full pipeline on one image and print raw OCR, the extracted packet and the rule results.

Usage (from backend/):
  python scripts/run_pipeline.py <image> [--facts '{"commodity_category": "general"}'] [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.pipeline import analyze_image  # noqa: E402
from app.rules_loader import get_ruleset  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--facts", default="{}", help="user facts as a JSON object")
    ap.add_argument("--json", action="store_true", help="print the full report JSON only")
    ap.add_argument("--save", action="store_true", help="store the analysis under data/results")
    args = ap.parse_args()

    report = analyze_image(get_ruleset(), args.image.read_bytes(), filename=args.image.name,
                           user_facts=json.loads(args.facts), persist=args.save)
    if args.json:
        print(report.model_dump_json(indent=2))
        return 0

    q = report.image_quality
    print(f"== Image {report.image.width}x{report.image.height}  quality={q.quality} {q.issues}  "
          f"blur={q.blur_score} mean_conf={q.mean_ocr_confidence}")
    print(f"\n== Raw OCR ({report.ocr.engine}, {report.ocr.duration_ms} ms, {len(report.ocr.lines)} lines)")
    for ln in report.ocr.lines:
        print(f"  {ln.confidence:.3f}  {ln.text}")

    print("\n== Packet")
    packet = {k: {"value": f.value, "confidence": f.confidence, "source": f.source}
              for k, f in report.packet.fields.items()}
    print(json.dumps(packet, indent=2, ensure_ascii=False))

    print("\n== Facts (non-default)")
    for k, v in report.facts.facts.items():
        src = report.facts.sources[k]
        if src in ("auto", "user"):
            print(f"  {k} = {v!r} [{src}]")

    print("\n== Rule results")
    for r in report.results:
        print(f"  {r.rule_id:16} {r.status:16} {r.reason[:120]}")
    print("\n== Summary", report.summary.counts)
    for g in report.global_flags:
        print(f"  [{g.level}] {g.message}")
    for w in report.warnings:
        print(f"  [warning] {w}")
    if args.save:
        print(f"\nSaved as analysis {report.analysis_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
