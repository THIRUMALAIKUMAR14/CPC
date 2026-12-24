"""API tests with an injected fake OCR backend and a temporary results directory."""
import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.ocr.ocr_engine import OcrEngine, set_ocr_engine
from app.schemas import AnalysisReport

OCR_ITEMS = [
    ([[30, 20], [400, 20], [400, 60], [30, 60]], "Detergent Powder", 0.99),
    ([[30, 80], [300, 80], [300, 110], [30, 110]], "Net Wt 500 g", 0.98),
    ([[30, 130], [560, 130], [560, 160], [30, 160]], "MRP Rs 120 (incl. of all taxes)", 0.97),
    ([[30, 180], [560, 180], [560, 210], [30, 210]], "Mfd by: Clean Home Products Pvt. Ltd.,", 0.97),
    ([[30, 230], [560, 230], [560, 260], [30, 260]], "Plot 12, MIDC, Pune 411019, Maharashtra", 0.96),
]


class FakeBackend:
    name = "fake-ocr"

    def recognize(self, image):
        return OCR_ITEMS


def _png() -> bytes:
    img = np.full((400, 700, 3), 255, np.uint8)
    cv2.putText(img, "label", (40, 200), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
    return cv2.imencode(".png", img)[1].tobytes()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "results"))
    monkeypatch.setenv("OCR_WARMUP_ON_STARTUP", "false")
    get_settings.cache_clear()
    set_ocr_engine(OcrEngine(backend_factory=FakeBackend))
    from app.main import app

    with TestClient(app) as c:
        yield c
    set_ocr_engine(None)
    get_settings.cache_clear()


def _analyze(client, facts=None):
    data = {"facts": json.dumps(facts)} if facts is not None else {}
    return client.post("/api/analyze", files={"file": ("label.png", _png(), "image/png")}, data=data)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["rules_count"] == 49 and body["llm_enabled"] is False


def test_analyze_returns_report_schema(client):
    r = _analyze(client)
    assert r.status_code == 200, r.text
    report = AnalysisReport.model_validate(r.json())
    by_id = {x.rule_id: x.status for x in report.results}
    assert by_id["R6_1_c"] == "DETECTED" and by_id["R6_1_e"] == "DETECTED" and by_id["R6_2"] == "MISSING"
    assert len(report.results) == 49

    # stored: report, image, PDF
    assert client.get(f"/api/analysis/{report.analysis_id}").json()["analysis_id"] == report.analysis_id
    img = client.get(f"/api/analysis/{report.analysis_id}/image")
    assert img.status_code == 200 and img.headers["content-type"].startswith("image/")
    pdf = client.get(f"/api/report/{report.analysis_id}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_analyze_with_user_facts(client):
    r = _analyze(client, {"commodity_category": "food"})
    by_id = {x["rule_id"]: x["status"] for x in r.json()["results"]}
    assert by_id["R6_1_a"] == "NOT_APPLICABLE"
    assert r.json()["facts"]["sources"]["commodity_category"] == "user"


def test_reevaluate_facts_and_field_overrides(client):
    report = _analyze(client).json()
    aid = report["analysis_id"]
    r = client.post("/api/reevaluate", json={
        "analysis_id": aid,
        "facts": {"commodity_category": "general"},
        "field_overrides": {"consumer_care_phone": "1800 123 4567", "consumer_care_email": "care@x.in"},
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["revision"] == 2 and body["user_facts"] == {"commodity_category": "general"}
    by_id = {x["rule_id"]: x["status"] for x in body["results"]}
    assert by_id["R6_2"] == "REVIEW_REQUIRED"  # phone + email now present, name/address still missing
    # overrides are applied to the original extraction, not stacked
    r2 = client.post("/api/reevaluate", json={"analysis_id": aid, "facts": {}, "field_overrides": {}})
    assert {x["rule_id"]: x["status"] for x in r2.json()["results"]}["R6_2"] == "MISSING"


def test_errors(client):
    assert client.post("/api/analyze", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    assert client.post("/api/analyze", files={"file": ("x.png", b"not really", "image/png")}).status_code == 400
    bad_facts = _analyze(client, {"commodity_category": "spaceship"})
    assert bad_facts.status_code == 422 and bad_facts.json()["detail"]["errors"]
    r = client.post("/api/analyze", files={"file": ("x.png", _png(), "image/png")}, data={"facts": "[1]"})
    assert r.status_code == 422
    assert client.get("/api/analysis/0123456789abcdef").status_code == 404
    assert client.get("/api/analysis/..%2F..%2Fetc").status_code == 404
    assert client.post("/api/reevaluate", json={"analysis_id": "nope"}).status_code == 404
    assert client.get("/api/report/0123456789abcdef/pdf").status_code == 404


def test_rules_endpoints(client):
    body = client.get("/api/rules").json()
    assert len(body["rules"]) == 49 and "commodity_category" in body["fact_definitions"]
    assert "sold_via_ecommerce" in body["assumed_false_facts"]
    r = client.post("/api/rules/reload")
    assert r.status_code == 200 and r.json()["rules_count"] == 49


def test_cors_allows_vite_dev_server(client):
    r = client.options("/api/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


class TwoSidedBackend:
    """Front photo carries the product and price; back photo carries the consumer care block."""
    name = "fake-ocr"
    FRONT = OCR_ITEMS
    BACK = [
        ([[30, 20], [600, 20], [600, 50], [30, 50]], "Consumer Care: Customer Care Manager,", 0.97),
        ([[30, 60], [600, 60], [600, 90], [30, 90]], "Clean Home Products Pvt. Ltd., Pune 411019", 0.96),
        ([[30, 100], [600, 100], [600, 130], [30, 130]], "Ph: 1800-123-4567 Email: care@cleanhome.in", 0.98),
    ]

    def __init__(self):
        self.calls = 0

    def recognize(self, image):
        self.calls += 1
        return self.FRONT if self.calls % 2 == 1 else self.BACK


@pytest.fixture()
def two_sided_client(tmp_path, monkeypatch):
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "results"))
    monkeypatch.setenv("OCR_WARMUP_ON_STARTUP", "false")
    get_settings.cache_clear()
    set_ocr_engine(OcrEngine(backend_factory=TwoSidedBackend))
    from app.main import app

    with TestClient(app) as c:
        yield c
    set_ocr_engine(None)
    get_settings.cache_clear()


def test_analyze_multiple_images(two_sided_client):
    files = [("files", ("front.png", _png(), "image/png")), ("files", ("back.png", _png(), "image/png"))]
    r = two_sided_client.post("/api/analyze", files=files, data={"sides": json.dumps(["Front", "Back"])})
    assert r.status_code == 200, r.text
    report = AnalysisReport.model_validate(r.json())
    assert [(i.index, i.side, i.filename) for i in report.images] == [(0, "Front", "front.png"), (1, "Back", "back.png")]
    assert {ln.image_index for ln in report.ocr.lines} == {0, 1}
    assert [ln.index for ln in report.ocr.lines] == list(range(len(report.ocr.lines)))
    by_id = {x.rule_id: x for x in report.results}
    # consumer care is only on the back photo, MRP only on the front: both are found
    assert by_id["R6_2"].status == "DETECTED" and by_id["R6_1_e"].status == "DETECTED"
    care_lines = {report.ocr.lines[i].image_index for e in by_id["R6_2"].evidence for i in e.line_indices}
    assert care_lines == {1}
    # back-photo boxes stay in that photo's own coordinates
    assert all(ln.bbox[3] <= 400 for ln in report.ocr.lines)
    assert two_sided_client.get(f"/api/analysis/{report.analysis_id}/image?index=1").status_code == 200
    assert two_sided_client.get(f"/api/analysis/{report.analysis_id}/image?index=5").status_code == 404
    # re-evaluation keeps the image list
    r2 = two_sided_client.post("/api/reevaluate", json={"analysis_id": report.analysis_id, "facts": {}})
    assert len(r2.json()["images"]) == 2


def test_single_file_still_reports_one_image(client):
    body = _analyze(client).json()
    assert len(body["images"]) == 1 and body["images"][0]["filename"] == "label.png"
    assert all(ln["image_index"] == 0 for ln in body["ocr"]["lines"])


def test_image_count_limits(client):
    assert client.post("/api/analyze", data={"facts": "{}"}).status_code == 422
    seven = [("files", (f"p{i}.png", _png(), "image/png")) for i in range(7)]
    assert client.post("/api/analyze", files=seven).status_code == 422


def test_report_has_screening_confidence(client):
    body = _analyze(client).json()
    c = body["summary"]["confidence"]
    assert 0 <= c["overall"] <= 100 and c["band"] in ("High", "Medium", "Low")
    assert set(c["components"]) == {"image_quality", "ocr_clarity", "extraction", "decisiveness"}
    pdf = client.get(f"/api/report/{body['analysis_id']}/pdf")
    assert pdf.status_code == 200


def test_report_has_compliance_score(client):
    body = _analyze(client).json()
    summary = body["summary"]
    counts = summary["counts"]
    score = summary["compliance_score"]
    app = counts["DETECTED"] + counts["MISSING"] + counts["REVIEW_REQUIRED"] + counts["OCR_UNCERTAIN"]
    if app > 0:
        expected = round(((counts["DETECTED"] * 1.0 + counts["REVIEW_REQUIRED"] * 0.5 + counts["OCR_UNCERTAIN"] * 0.5) / app) * 100, 1)
        assert score == expected
        assert 0 <= score <= 100
    else:
        assert score is None

    pdf = client.get(f"/api/report/{body['analysis_id']}/pdf")
    assert pdf.status_code == 200 and len(pdf.content) > 1000

