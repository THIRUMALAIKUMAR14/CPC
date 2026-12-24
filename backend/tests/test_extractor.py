from app.extraction.anchors import find_hits
from app.extraction.extractor import apply_overrides, build_rows, extract
from app.schemas import OcrLine
from tests.conftest import lines_from_spec


def test_rows_merge_split_boxes():
    lines = [
        OcrLine(index=0, text="Net Wt:", confidence=0.99, bbox=[10, 100, 90, 124]),
        OcrLine(index=1, text="500 g", confidence=0.91, bbox=[100, 102, 160, 126]),
        OcrLine(index=2, text="MRP Rs 50", confidence=0.95, bbox=[10, 150, 120, 174]),
    ]
    rows = build_rows(lines)
    assert [r.text for r in rows] == ["Net Wt: 500 g", "MRP Rs 50"]
    assert rows[0].line_indices == [0, 1] and rows[0].confidence == 0.91


def test_split_boxes_extract_quantity(ruleset):
    lines = [
        OcrLine(index=0, text="500 g", confidence=0.95, bbox=[100, 100, 160, 124]),
        OcrLine(index=1, text="Net Wt:", confidence=0.99, bbox=[10, 101, 90, 125]),
    ]
    pk = extract(lines, ruleset)
    assert pk.fields["net_quantity"].parsed["quantity"]["base_value"] == 500


def test_anchor_punctuation_and_overlap(ruleset):
    rows = build_rows(lines_from_spec(["M.R.P. Rs 99", "Mfd. by ABC Ltd", "MFG: 03/2026"]))
    strong, _ = find_hits(rows, ruleset)
    groups = [(h.row, h.group) for h in strong]
    assert (0, "mrp") in groups
    assert (1, "manufacturer_details") in groups and (1, "mfg_date") not in groups
    assert (2, "mfg_date") in groups


def test_fuzzy_anchor_absorbs_ocr_slip(ruleset):
    pk = extract(lines_from_spec(["Manufactured bv: Acme Industries Pvt. Ltd., 3 MG Road, Bengaluru 560001"]), ruleset)
    assert pk.get("manufacturer_name").value == "Acme Industries Pvt. Ltd."
    assert "560001" in pk.get("manufacturer_address").value


def test_weak_fuzzy_anchor_becomes_candidate(ruleset):
    pk = extract(lines_from_spec(["Cnsumr Cre: 1800 22 3344"]), ruleset)
    assert "consumer_care" in pk.candidates


def test_row_order_mfg_and_expiry_on_one_line(ruleset):
    pk = extract(lines_from_spec(["MFG: 05/2026 EXP: 04/2027"]), ruleset)
    assert pk.fields["mfg_date"].parsed["date"]["month"] == 5
    assert pk.fields["use_by"].parsed["date"]["year"] == 2027


def test_consumer_care_above_address_reference(ruleset):
    pk = extract(lines_from_spec([
        "Mfd by: Acme Industries Pvt. Ltd., 3 MG Road, Bengaluru 560001",
        "For complaints write to Consumer Care Cell at the above address",
        "Toll free 1800 425 1111, email: help@acme.in",
    ]), ruleset)
    assert pk.fields["consumer_care_address"].source == "reference"
    assert pk.get("consumer_care_name") is not None
    assert pk.fields["consumer_care_phone"].value == "1800 425 1111"


def test_overrides_reparse(ruleset):
    pk = extract(lines_from_spec(["Detergent Powder"]), ruleset)
    pk2 = apply_overrides(pk, {"net_quantity": "Net Wt 1 kg", "mrp": "MRP Rs 99", "generic_name": ""})
    assert pk2.fields["net_quantity"].parsed["quantity"]["base_value"] == 1000
    assert pk2.fields["mrp"].parsed["money"]["amount"] == 99 and pk2.fields["mrp"].source == "user"
    assert pk2.get("generic_name") is None
    assert pk.get("generic_name") is not None  # original packet untouched


def test_mfg_licence_is_not_a_date(ruleset):
    pk = extract(lines_from_spec(["Mfg. Lic. No. 12/345"]), ruleset)
    assert pk.get("mfg_date") is None


def test_batch_and_lot_extraction(ruleset):
    pk = extract(lines_from_spec([
        "Organic Fertilizer",
        "Batch No: GF2503",
        "MFG DATE: 12 MAR 2025",
        "EXPIRY: 12 MAR 2027",
    ]), ruleset)
    assert pk.batch is not None
    assert pk.batch.batch_number == "GF2503"
    assert "2025" in pk.batch.manufacture_date
    assert "2027" in pk.batch.expiry_date
    assert pk.batch.date_relationship_status == "VALID"
    assert "valid" in pk.batch.date_relationship_reason.lower()

