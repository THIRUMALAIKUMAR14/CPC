"""End-to-end API check against a real uvicorn server and the real OCR model.

Starts `uvicorn app.main:app` on the given port, waits for the OCR model, calls /api/health,
POSTs the synthetic label to /api/analyze, validates the response against the report schema,
re-evaluates, downloads the PDF, then stops the server.

Usage (from backend/): python scripts/verify_api.py [--port 8000] [--image data/samples/synthetic_label.png]
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.schemas import AnalysisReport, HealthResponse  # noqa: E402


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--image", type=Path, default=BACKEND_DIR / "data" / "samples" / "synthetic_label.png")
    ap.add_argument("--timeout", type=float, default=240.0)
    args = ap.parse_args()

    if not args.image.exists():
        from scripts.make_synthetic_label import make_label  # noqa: E402

        make_label(args.image)
    if not port_free(args.port):
        print(f"FAIL: port {args.port} is already in use")
        return 1

    base = f"http://127.0.0.1:{args.port}"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(args.port)],
        cwd=BACKEND_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    failures: list[str] = []
    try:
        deadline = time.time() + args.timeout
        health = None
        with httpx.Client(base_url=base, timeout=120) as client:
            while time.time() < deadline:
                if server.poll() is not None:
                    raise SystemExit("FAIL: server exited early:\n" + (server.stdout.read() if server.stdout else ""))
                try:
                    health = HealthResponse.model_validate(client.get("/api/health").json())
                    if health.ocr_ready or health.ocr_error:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(1.0)
            if health is None:
                raise SystemExit("FAIL: server did not answer /api/health")
            print(f"health: {health.model_dump()}")
            if not health.ocr_ready:
                failures.append(f"OCR not ready: {health.ocr_error}")

            started = time.perf_counter()
            r = client.post("/api/analyze", files={"file": (args.image.name, args.image.read_bytes(), "image/png")})
            elapsed = time.perf_counter() - started
            if r.status_code != 200:
                raise SystemExit(f"FAIL: /api/analyze -> {r.status_code} {r.text[:500]}")
            report = AnalysisReport.model_validate(r.json())  # raises if the response does not match the schema
            print(f"analyze: {elapsed:.1f}s, {len(report.ocr.lines)} OCR lines, summary {report.summary.counts}")
            if len(report.results) != health.rules_count:
                failures.append(f"expected {health.rules_count} results, got {len(report.results)}")
            by_id = {x.rule_id: x.status for x in report.results}
            for rule_id in ("R6_1_a", "R6_1_c", "R6_1_d", "R6_1_e", "R6_2"):
                if by_id.get(rule_id) != "DETECTED":
                    failures.append(f"{rule_id} expected DETECTED on the synthetic label, got {by_id.get(rule_id)}")

            rr = client.post("/api/reevaluate", json={"analysis_id": report.analysis_id, "facts": {"physical_form": "solid"}})
            if rr.status_code != 200:
                failures.append(f"/api/reevaluate -> {rr.status_code}")
            else:
                r2 = AnalysisReport.model_validate(rr.json())
                print(f"reevaluate: revision {r2.revision}, R12_2 -> {next(x.status for x in r2.results if x.rule_id == 'R12_2')}")

            pdf = client.get(f"/api/report/{report.analysis_id}/pdf")
            if pdf.status_code != 200 or not pdf.content.startswith(b"%PDF"):
                failures.append(f"PDF download failed: {pdf.status_code}")
            else:
                print(f"pdf: {len(pdf.content)} bytes")
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
        print("server stopped")

    if failures:
        print("FAIL:\n  " + "\n  ".join(failures))
        return 1
    print("PASS: API verified end to end")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
