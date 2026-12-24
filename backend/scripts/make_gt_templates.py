"""Create PRE-FILLED ground-truth templates ("verified": false) from the current pipeline.

The template holds what the pipeline currently reads. A person must correct every value against the
real packet and then set "verified": true; evaluate.py ignores unverified files. Nothing is invented:
values come only from the pipeline output, and fields it did not find are null.

Usage (from backend/):  python scripts/make_gt_templates.py [--packet NAME] [--force]
  --force  overwrite an existing template that is still unverified (verified files are never touched)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from eval_lib import EVAL_FIELDS, GT_DIR, IMAGES_DIR, discover_packets, load_gt

from app.pipeline import ImageInput, analyze_images
from app.rules_loader import get_ruleset


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packet")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    GT_DIR.mkdir(parents=True, exist_ok=True)
    packets = discover_packets()
    if args.packet:
        packets = {k: v for k, v in packets.items() if k == args.packet}
    if not packets:
        print(f"No photos found in {IMAGES_DIR} (expected <packet>_<side>.jpg)")
        return 1
    rs = get_ruleset()
    for packet, photos in packets.items():
        existing = load_gt(packet)
        if existing and (existing.get("verified") or not args.force):
            print(f"skip {packet}: ground truth exists{' (verified)' if existing.get('verified') else ''}")
            continue
        inputs = [ImageInput(p.read_bytes(), p.name, "", side.title()) for side, p in photos]
        report = analyze_images(rs, inputs, persist=False)
        fields = {f: (report.packet.fields[f].value if f in report.packet.fields else None) for f in EVAL_FIELDS}
        template = {
            "packet": packet,
            "verified": False,
            "instructions": "PRE-FILLED FROM THE PIPELINE. Check every value against the physical packet, fix it "
                            "(null = not printed on the packet), fix context and rule statuses, then set verified=true.",
            "generated": {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "rules_version": report.rules_version, "photos": [p.name for _, p in photos]},
            "context": {k: report.facts.facts[k] for k in ("package_type", "commodity_category", "is_imported",
                                                            "physical_form")},
            "fields": fields,
            "rules": {r.rule_id: r.status for r in report.results},
        }
        path = GT_DIR / f"{packet}.json"
        path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {path.relative_to(GT_DIR.parent.parent)} (verified=false; please review)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
