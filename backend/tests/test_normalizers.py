import pytest

from app import normalizers as n


@pytest.mark.parametrize(
    "text, value, unit, kind, base",
    [
        ("Net Wt. 500 g", 500, "g", "mass", 500),
        ("NET WT 500GMS", 500, "g", "mass", 500),
        ("Net Qty: 1.5 kg", 1.5, "kg", "mass", 1500),
        ("Net Vol 750 ml", 750, "ml", "volume", 750),
        ("Net content 1 L", 1, "L", "volume", 1000),
        ("2 Ltr", 2, "L", "volume", 2000),
        ("Net Qty 0,5 kg", 0.5, "kg", "mass", 500),
        ("Length 5 m", 5, "m", "length", 500),
        ("Contents: 10 pieces", 10, "count", "number", 10),
        ("12 N", 12, "count", "number", 12),
        ("Net Wt 200 mg", 200, "mg", "mass", 0.2),
    ],
)
def test_parse_quantity(text, value, unit, kind, base):
    q = n.parse_quantity(text)
    assert q is not None
    assert (q.value, q.unit, q.qty_kind) == (value, unit, kind)
    assert q.base_value == pytest.approx(base)


def test_compound_quantity():
    q = n.parse_quantity("Net Wt 1 kg 500 g")
    assert q.compound and q.base_value == 1500 and q.unit == "kg"


def test_quantity_ignores_unit_price_and_prefers_si():
    assert n.parse_quantity("Unit sale price Rs 0.24 per g") is None
    q = n.parse_quantity("Net Wt 16 oz (453 g)")
    assert q.unit == "g" and not q.non_si
    only_non_si = n.parse_quantity("Net Wt 16 oz")
    assert only_non_si.non_si and only_non_si.unit == "oz"


def test_quantity_not_confused_by_address_or_state():
    assert n.parse_quantity("Pune 411001 Maharashtra") is None
    assert n.parse_quantity("Made in India") is None


def test_count_prefix():
    q = n.parse_quantity("No. 6")
    assert q.qty_kind == "number" and q.value == 6


def test_multipack():
    mp = n.parse_multipack("Net Wt 100 g (10 x 10 g)")
    assert (mp.count, mp.each_base, mp.total_base) == (10, 10, 100)
    assert n.parse_multipack("10 N × 10 g").count == 10
    assert n.parse_multipack("Net Wt 500 g") is None


def test_non_si_detection():
    pats = ["oz", "fl oz", "lb", "lbs", "pound", "ounce", "inch", "in\\.", "ft", "feet"]
    assert "oz" in n.find_non_si_units("Net Wt 16 oz", pats)
    assert n.find_non_si_units("Net Wt 500 g, made in India", pats) == []


def test_to_base_conversions():
    assert n.to_base(1, "kg") == (1000.0, "mass")
    assert n.to_base(1.5, "L") == (1500.0, "volume")
    assert n.to_base(2, "m") == (200.0, "length")
    assert n.to_base(1, "m2")[0] == pytest.approx(10000)
    with pytest.raises(ValueError):
        n.to_base(1, "furlong")


@pytest.mark.parametrize(
    "text, amount, indian",
    [
        ("MRP ₹ 120.00 (incl. of all taxes)", 120.0, True),
        ("M.R.P. Rs.99.50", 99.5, True),
        ("MRP: INR 1,250.00", 1250.0, True),
        ("MRP Rs 50/-", 50.0, True),
        ("MRP 45.00", 45.0, False),
        ("MRP $ 12", 12.0, False),
    ],
)
def test_parse_money(text, amount, indian):
    m = n.parse_money(text)
    assert m.amount == amount and m.is_indian_currency is indian


def test_parse_money_none():
    assert n.parse_money("Maximum retail price") is None


def test_indian_currency_patterns():
    pats = ["rs", "rs.", "₹", "inr"]
    assert n.has_indian_currency("MRP ₹120", pats)
    assert n.has_indian_currency("MRP Rs. 120", pats)
    assert not n.has_indian_currency("Price USD 12 (hrs)", pats)


@pytest.mark.parametrize(
    "text, month, year",
    [
        ("Mfg: 05/2026", 5, 2026),
        ("MFD 05-26", 5, 2026),
        ("Mfg. Dt. 12/03/2026", 3, 2026),
        ("Date of Mfg: MAR 2026", 3, 2026),
        ("Mfg: March'26", 3, 2026),
        ("Mfg 15 Aug 2025", 8, 2025),
        ("MFG 2026-02", 2, 2026),
        ("Mfd on 2026.07.14", 7, 2026),
    ],
)
def test_parse_month_year(text, month, year):
    d = n.parse_month_year(text)
    assert d is not None and (d.month, d.year) == (month, year)


def test_parse_month_year_rejects_nonsense():
    assert n.parse_month_year("Mfg: 45/2026") is None
    assert n.parse_month_year("Batch No B123") is None


def test_relative_period():
    r = n.parse_relative_period("Best before 12 months from manufacture")
    assert r["months"] == 12 and r["reference"].startswith("manufacture")
    assert n.parse_relative_period("Use within 2 years")["months"] == 24
    assert n.parse_relative_period("Best before") is None


def test_pin_codes_and_places():
    assert n.find_pin_codes("Plot 12, MIDC, Pune 411 001, Maharashtra") == ["411001"]
    assert n.find_pin_codes("Phone 1800 123 4567") == []
    assert n.find_pin_codes("PIN 011001") == []
    assert "maharashtra" in n.find_city_or_state("Pune, Maharashtra")
    assert n.find_city_or_state("Some Street 12") == []
    assert n.mentions_india("Made in India")


def test_phones_and_emails():
    assert n.find_phones("Toll free: 1800-123-4567") == ["1800-123-4567"]
    assert n.find_phones("Call +91 9876543210") == ["+91 9876543210"]
    assert n.find_phones("Pune 411001") == []
    assert n.find_emails("email: care @abcfoods . com") == ["care@abcfoods.com"]
    assert n.find_emails("write to care@abc.co.in") == ["care@abc.co.in"]
    assert n.find_emails("no email here") == []


def test_ean():
    assert n.ean_checksum_valid("4006381333931")
    assert not n.ean_checksum_valid("4006381333932")
    assert not n.ean_checksum_valid("12345")


def test_languages_and_normalize():
    assert n.detect_languages("Detergent powder for washing machines") == ["en"]
    assert "hi" in n.detect_languages("डिटर्जेंट पाउडर कपड़े धोने के लिए उत्तम")
    assert n.normalize_text("10  ×  10 g") == "10 x 10 g"
    assert n.match_key("M.R.P.:  Rs") == "m.r.p.: rs"
    assert n.to_float("1,250.50") == 1250.5
