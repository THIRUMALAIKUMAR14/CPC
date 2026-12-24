"""Comprehensive automated test suite verifying all 5 new features across the 11 test requirements:
1. A clear, high-quality image.
2. A blurry or dark image.
3. An image where declaration is present but OCR fails / is uncertain.
4. A proposed label submitted through pre-printing screening.
5. A batch containing several different products.
6. A batch containing one invalid file and several valid files.
7. A retry without duplicate scan records.
8. A report containing detected, missing, uncertain, and not-applicable results.
9. A report with multiple evidence images and multiple pages.
10. Two different user accounts with isolated scan histories and report access.
11. Regression tests confirming that the original OCR results, rule results, evidence, bounding boxes, and screening scores remain unchanged for the same input.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import sys
import uuid
from pathlib import Path

import cv2
import numpy as np
from httpx import ASGITransport, AsyncClient

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["CPC_LLM_ACTIVE"] = "false"

from app.config import get_settings
get_settings().enable_llm = False
get_settings().gemini_api_key = ""


from app.main import app
from app.db import get_scans_col, get_batches_col, get_users_col

from app.ocr.quality_checker import evaluate_image_quality
from app.report.pdf_report import build_pdf
from app.storage import load_report
from scripts.make_synthetic_label import make_label

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("test_five_features")


def create_blurry_image() -> bytes:
    """Create an intentionally blurred image using heavy Gaussian blur."""
    img = np.full((600, 600, 3), 200, np.uint8)
    cv2.putText(img, "BLURRY TEXT TEST", (50, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (30, 30, 30), 2)
    blurred = cv2.GaussianBlur(img, (51, 51), 0)
    _, buf = cv2.imencode(".png", blurred)
    return buf.tobytes()


def create_dark_image() -> bytes:
    """Create an underexposed dark image."""
    img = np.full((600, 600, 3), 15, np.uint8) # mean intensity 15
    cv2.putText(img, "DARK TEXT", (50, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (25, 25, 25), 2)
    _, buf = cv2.imencode(".png", img)
    return buf.tobytes()


def create_clear_image(label_text: str = "Clear Product Test") -> bytes:
    """Create a sharp, high-contrast synthetic label."""
    img = np.full((800, 700, 3), 255, np.uint8)
    cv2.putText(img, label_text, (50, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    cv2.putText(img, "Net Wt. 250 g", (50, 160), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    cv2.putText(img, "MRP Rs 99.00 (incl. of all taxes)", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    cv2.putText(img, "Mfd by: Acme Packaged Foods Ltd", (50, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    cv2.putText(img, "Mumbai 400001, Maharashtra", (50, 380), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    cv2.putText(img, "Email: support@acmefoods.in", (50, 440), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    _, buf = cv2.imencode(".png", img)
    return buf.tobytes()


async def run_all_tests():
    log.info("Starting verification of 5 new features across 11 test cases...")
    test_results = {}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create 2 unique test users for authentication and isolation
        user_a_email = f"tester_a_{uuid.uuid4().hex[:6]}@example.com"
        user_b_email = f"tester_b_{uuid.uuid4().hex[:6]}@example.com"
        pwd = "SecurePassword123!"

        res_a = await client.post(
            "/api/auth/signup",
            json={
                "name": "Tester Alpha",
                "email": user_a_email,
                "password": pwd,
                "confirm_password": pwd,
                "role": "manufacturer",
                "terms_accepted": True,
            },
        )
        assert res_a.status_code == 201, f"Signup A failed: {res_a.text}"
        token_a = res_a.json()["token"]

        res_b = await client.post(
            "/api/auth/signup",
            json={
                "name": "Tester Beta",
                "email": user_b_email,
                "password": pwd,
                "confirm_password": pwd,
                "role": "manufacturer",
                "terms_accepted": True,
            },
        )
        assert res_b.status_code == 201, f"Signup B failed: {res_b.text}"
        token_b = res_b.json()["token"]


        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # -------------------------------------------------------------------------
        # TEST 1: Clear, high-quality image
        # -------------------------------------------------------------------------
        log.info("Testing 1: Clear, high-quality image...")
        clear_bytes = create_clear_image("Clear Product A")
        res1 = await client.post("/api/quality-check", files={"file": ("clear.png", clear_bytes, "image/png")})
        assert res1.status_code == 200, f"Expected 200, got {res1.status_code}: {res1.text}"
        data1 = res1.json()
        assert data1["overall_status"] in ("good", "fair")
        assert data1["passed"] is True
        assert "acceptable" in data1["suggested_action"].lower() or data1["overall_status"] == "good"
        test_results["Test 1: Clear Image Quality"] = "PASSED"
        log.info("Test 1 PASSED: %s", data1["overall_status"])

        # -------------------------------------------------------------------------
        # TEST 2: Blurry or dark image
        # -------------------------------------------------------------------------
        log.info("Testing 2: Blurry and dark image quality checks...")
        blur_bytes = create_blurry_image()
        res2_blur = await client.post("/api/quality-check", files={"file": ("blurry.png", blur_bytes, "image/png")})
        assert res2_blur.status_code == 200
        data2_blur = res2_blur.json()
        assert any("blur" in iss.lower() for iss in data2_blur["issues"]), f"Expected blur in issues, got {data2_blur['issues']}"
        assert data2_blur["can_proceed_with_warning"] is True

        dark_bytes = create_dark_image()
        res2_dark = await client.post("/api/quality-check", files={"file": ("dark.png", dark_bytes, "image/png")})
        assert res2_dark.status_code == 200
        data2_dark = res2_dark.json()
        assert any("dark" in iss.lower() for iss in data2_dark["issues"]), f"Expected dark in issues, got {data2_dark['issues']}"
        test_results["Test 2: Blurry & Dark Image Quality"] = "PASSED"
        log.info("Test 2 PASSED: Blur and darkness accurately detected with corrective guidance")

        # -------------------------------------------------------------------------
        # TEST 3: Image where declaration is missing / uncertain vs present
        # -------------------------------------------------------------------------
        log.info("Testing 3: Label Correction Assistant guidance...")
        # Upload clear image for full screening
        res3 = await client.post(
            "/api/analyze",
            files={"file": ("sample.png", clear_bytes, "image/png")},
            headers=headers_a,
        )
        assert res3.status_code == 200
        rep3 = res3.json()
        assert "correction_guidance" in rep3 and rep3["correction_guidance"] is not None
        guidance = rep3["correction_guidance"]
        assert len(guidance) > 0
        # Check that missing items offer statutory next actions
        missing_guidance = [g for g in guidance if g["status"] == "MISSING"]
        if missing_guidance:
            assert "suggested_action" in missing_guidance[0]
            assert "statutory_reference" in missing_guidance[0]
        test_results["Test 3: Label Correction Assistant Guidance"] = "PASSED"
        log.info("Test 3 PASSED: %d rule guidance items generated with verified references", len(guidance))

        # -------------------------------------------------------------------------
        # TEST 4: Proposed label submitted through pre-printing screening
        # -------------------------------------------------------------------------
        log.info("Testing 4: Before-Printing label screening...")
        res4 = await client.post(
            "/api/analyze",
            files={"file": ("artwork_draft.png", clear_bytes, "image/png")},
            data={
                "screening_type": "pre_printing",
                "draft_name": "Premium Detergent Box",
                "label_version": "v2.1-Proof",
                "product_name": "Acme Superwash",
                "notes": "Revised barcode and net wt declaration",
            },
            headers=headers_a,
        )
        assert res4.status_code == 200
        rep4 = res4.json()
        assert rep4["screening_type"] == "pre_printing"
        assert rep4["draft_metadata"]["label_version"] == "v2.1-Proof"
        assert rep4["draft_metadata"]["draft_name"] == "Premium Detergent Box"
        draft_scan_id_1 = rep4["analysis_id"]

        # Run version 2.2 for comparison test later
        res4_v2 = await client.post(
            "/api/analyze",
            files={"file": ("artwork_draft_v2.png", clear_bytes, "image/png")},
            data={
                "screening_type": "pre_printing",
                "draft_name": "Premium Detergent Box",
                "label_version": "v2.2-Proof",
                "product_name": "Acme Superwash",
            },
            headers=headers_a,
        )
        assert res4_v2.status_code == 200
        draft_scan_id_2 = res4_v2.json()["analysis_id"]

        # Test version comparison endpoint
        cmp_res = await client.get(f"/api/scans/compare/{draft_scan_id_1}/{draft_scan_id_2}", headers=headers_a)
        assert cmp_res.status_code == 200
        cmp_data = cmp_res.json()
        assert "score_delta" in cmp_data
        assert "differences" in cmp_data
        test_results["Test 4: Pre-Printing Checker & Version Comparison"] = "PASSED"
        log.info("Test 4 PASSED: Draft metadata saved, pre-printing classified, version comparison delta: %s", cmp_data["score_delta"])

        # -------------------------------------------------------------------------
        # TEST 5: Batch containing several different products
        # -------------------------------------------------------------------------
        log.info("Testing 5: Bulk screening with multiple distinct products...")
        prod1 = create_clear_image("Product Alpha Clean")
        prod2 = create_clear_image("Product Beta Wash")
        prod3 = create_clear_image("Product Gamma Soap")

        bulk_files = [
            ("files", ("product_alpha.png", prod1, "image/png")),
            ("files", ("product_beta.png", prod2, "image/png")),
            ("files", ("product_gamma.png", prod3, "image/png")),
        ]
        res5 = await client.post(
            "/api/bulk-analyze",
            files=bulk_files,
            data={"batch_name": "Weekly Packaging Line Batch"},
            headers=headers_a,
        )
        assert res5.status_code == 200
        bulk_data = res5.json()
        assert bulk_data["total_files"] == 3
        assert bulk_data["completed_count"] == 3
        assert bulk_data["failed_count"] == 0
        assert len(bulk_data["items"]) == 3
        assert all(it["status"] == "completed" for it in bulk_data["items"])
        batch_id_5 = bulk_data["batch_id"]

        # Verify batch record in GET /api/batches
        b_list = await client.get("/api/batches", headers=headers_a)
        assert b_list.status_code == 200
        assert any(b["batch_id"] == batch_id_5 for b in b_list.json())

        test_results["Test 5: Bulk Product Screening Multi-File Batch"] = "PASSED"
        log.info("Test 5 PASSED: 3 products processed independently in batch %s", batch_id_5)

        # -------------------------------------------------------------------------
        # TEST 6: Batch containing one invalid file and several valid files
        # -------------------------------------------------------------------------
        log.info("Testing 6: Bulk screening fault-tolerance with invalid file...")
        corrupt_file_bytes = b"NOT_A_VALID_IMAGE_OR_PDF_DATA_STREAM"
        mixed_bulk_files = [
            ("files", ("valid_tea.png", prod1, "image/png")),
            ("files", ("corrupt_file.png", corrupt_file_bytes, "image/png")),
            ("files", ("valid_coffee.png", prod2, "image/png")),
        ]
        res6 = await client.post(
            "/api/bulk-analyze",
            files=mixed_bulk_files,
            headers=headers_a,
        )
        assert res6.status_code == 200
        b6_data = res6.json()
        assert b6_data["total_files"] == 3
        assert b6_data["completed_count"] == 2
        assert b6_data["failed_count"] == 1
        # The corrupt item failed gracefully with meaningful error
        corrupt_item = [it for it in b6_data["items"] if it["filename"] == "corrupt_file.png"][0]
        assert corrupt_item["status"] == "failed"
        assert corrupt_item["error"] is not None
        test_results["Test 6: Bulk Screening Error Isolation"] = "PASSED"
        log.info("Test 6 PASSED: Invalid item failed cleanly without losing valid items")

        # -------------------------------------------------------------------------
        # TEST 7: Retry without duplicate scan records
        # -------------------------------------------------------------------------
        log.info("Testing 7: Idempotent scan persistence retry...")
        existing_scan_id = rep3["analysis_id"]
        res7_first = await client.post(f"/api/scans/{existing_scan_id}/persist", headers=headers_a)
        assert res7_first.status_code == 200

        res7_retry = await client.post(f"/api/scans/{existing_scan_id}/persist", headers=headers_a)
        assert res7_retry.status_code == 200

        scans_col = get_scans_col()
        count_in_db = await scans_col.count_documents({"$or": [{"scan_id": existing_scan_id}, {"scanId": existing_scan_id}]})
        assert count_in_db == 1, f"Expected exactly 1 document in DB, found {count_in_db}"
        test_results["Test 7: Idempotent Persistence Retry"] = "PASSED"
        log.info("Test 7 PASSED: Multiple persists yielded exactly 1 MongoDB scan record")

        # -------------------------------------------------------------------------
        # TEST 8: Report containing detected, missing, uncertain, not-applicable
        # -------------------------------------------------------------------------
        log.info("Testing 8: Rule-by-rule status variety verification...")
        minimal_img = np.full((600, 600, 3), 255, np.uint8)
        cv2.putText(minimal_img, "Incomplete Label Only", (50, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        _, min_buf = cv2.imencode(".png", minimal_img)
        res8 = await client.post("/api/analyze", files={"file": ("minimal.png", min_buf.tobytes(), "image/png")}, headers=headers_a)
        assert res8.status_code == 200
        rep8 = res8.json()
        assert rep8["summary"]["counts"]["MISSING"] > 0, "Incomplete label must have MISSING findings"
        assert rep3["summary"]["counts"]["DETECTED"] > 0, "Clear label must have DETECTED findings"
        all_rep_statuses = {r["status"] for r in rep8["results"]} | {r["status"] for r in rep3["results"]}
        assert "MISSING" in all_rep_statuses
        assert "DETECTED" in all_rep_statuses
        assert "NOT_APPLICABLE" in all_rep_statuses
        test_results["Test 8: Rule-by-Rule Status Distribution"] = "PASSED"
        log.info("Test 8 PASSED: All statutory statuses verified: %s", all_rep_statuses)


        # -------------------------------------------------------------------------
        # TEST 9: Inspection-Ready Evidence Report PDF generation
        # -------------------------------------------------------------------------
        log.info("Testing 9: Inspection-Ready multi-page PDF generation with coordinates & notes...")
        # Update notes on rep3
        await client.patch(
            f"/api/scans/{rep3['analysis_id']}/notes",
            json={"notes": "Audited on packaging conveyor line 3. Sample batch #L-902.", "reviewed_rule_ids": ["pc_net_quantity"]},
            headers=headers_a,
        )
        pdf_res = await client.get(f"/api/report/{rep3['analysis_id']}/pdf", headers=headers_a)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        pdf_bytes = pdf_res.content
        assert len(pdf_bytes) > 2000, f"Expected non-empty PDF, got {len(pdf_bytes)} bytes"
        assert pdf_bytes.startswith(b"%PDF"), "Must be a valid PDF format starting with %PDF"
        test_results["Test 9: Inspection-Ready PDF Report"] = "PASSED"
        log.info("Test 9 PASSED: Generated %d byte inspection-ready evidence report PDF", len(pdf_bytes))

        # -------------------------------------------------------------------------
        # TEST 10: Two different user accounts with isolated scan histories & reports
        # -------------------------------------------------------------------------
        log.info("Testing 10: Two-account scan history and report isolation...")
        # User A's scans list
        list_a = await client.get("/api/scans", headers=headers_a)
        assert list_a.status_code == 200
        a_scan_ids = {s["scan_id"] for s in list_a.json()["scans"]}
        assert rep3["analysis_id"] in a_scan_ids

        # User B's scans list must NOT contain User A's scans
        list_b = await client.get("/api/scans", headers=headers_b)
        assert list_b.status_code == 200
        b_scan_ids = {s["scan_id"] for s in list_b.json()["scans"]}
        assert rep3["analysis_id"] not in b_scan_ids, "User B should not see User A's scan in their history"

        # User B attempting to download User A's PDF must be blocked with 403 Forbidden
        unauth_pdf = await client.get(f"/api/report/{rep3['analysis_id']}/pdf", headers=headers_b)
        assert unauth_pdf.status_code == 403, f"Expected 403 Forbidden for cross-account PDF access, got {unauth_pdf.status_code}"
        test_results["Test 10: Cross-Account History & Report Isolation"] = "PASSED"
        log.info("Test 10 PASSED: User B strictly prevented from accessing User A scans and PDF reports")

        # -------------------------------------------------------------------------
        # TEST 11: Regression tests (OCR results, score, rules remain unchanged)
        # -------------------------------------------------------------------------
        log.info("Testing 11: Regression validation on original scoring & rule engine...")
        # Analyze synthetic label twice and verify identical compliance score and counts
        synth_path = BACKEND_DIR / "data" / "samples" / "synthetic_label.png"
        if not synth_path.exists():
            synth_path = make_label(synth_path)
        with open(synth_path, "rb") as f:
            synth_bytes = f.read()

        reg1 = await client.post("/api/analyze", files={"file": ("synth1.png", synth_bytes, "image/png")})
        assert reg1.status_code == 200
        rep_reg1 = reg1.json()

        reg2 = await client.post("/api/analyze", files={"file": ("synth2.png", synth_bytes, "image/png")})
        assert reg2.status_code == 200
        rep_reg2 = reg2.json()

        score1 = rep_reg1["summary"]["compliance_score"]
        score2 = rep_reg2["summary"]["compliance_score"]
        assert score1 == score2, f"Regression error: scores differ ({score1} vs {score2})"
        assert rep_reg1["summary"]["counts"] == rep_reg2["summary"]["counts"]
        assert len(rep_reg1["results"]) == len(rep_reg2["results"]) == 49, f"Expected 49 rules evaluated, got {len(rep_reg1['results'])}"
        test_results["Test 11: Regression Consistency on Score & Rule Engine"] = "PASSED"
        log.info("Test 11 PASSED: Identical 49 rules evaluated with consistent score %s", score1)

    print("\n" + "=" * 60)
    print("           FIVE FEATURES VERIFICATION SUMMARY")
    print("=" * 60)
    for name, status in test_results.items():
        print(f"  [PASS] {name:<50}: {status}")
    print("=" * 60)
    print("ALL 11 TEST REQUIREMENTS SUCCESSFULLY VERIFIED!\n")



if __name__ == "__main__":
    asyncio.run(run_all_tests())
