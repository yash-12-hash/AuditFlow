from decimal import Decimal

import pytest

from app.models.verification import RuleStatus
from app.normalization.normalizer import (
    normalize_country,
    normalize_currency,
    normalize_date,
    normalize_identifier,
    normalize_party_name,
    normalize_weight_to_kg,
    parse_decimal,
)
from app.reconciliation.engine import DocumentFieldSnapshot, ShipmentBundle
from app.risk.scorer import calculate_risk_score
from app.rules.engine import execute_all_rules


def _snap(doc_type: str, field: str, val: str, unit: str | None = None, conf: float = 0.95) -> DocumentFieldSnapshot:
    return DocumentFieldSnapshot(
        document_id=f"doc-{doc_type}",
        document_version_id=f"ver-{doc_type}",
        document_type=doc_type,
        filename=f"{doc_type}.pdf",
        field_name=field,
        raw_value=val,
        normalized_value=val,
        unit=unit,
        source_page=1,
        bounding_box={"x0": 10, "y0": 10, "x1": 100, "y1": 20},
        supporting_text=f"{field}: {val}",
        confidence=conf,
        review_status="extracted",
    )


def test_normalization_countries_weights_dates():
    assert normalize_country("Germany") == "DE"
    assert normalize_country("Deutschland") == "DE"
    assert normalize_country("de") == "DE"
    assert normalize_country("Viet Nam") == "VN"
    assert normalize_currency("us$") == "USD"
    assert normalize_currency("₹") == "INR"
    assert parse_decimal("1,250.50") == Decimal("1250.50")

    kg1, u1 = normalize_weight_to_kg("1", "metric tonne")
    kg2, u2 = normalize_weight_to_kg("1000", "kg")
    assert kg1 == kg2 == Decimal("1000.0000")
    assert u1 == u2 == "kg"

    assert normalize_identifier("mscu-1234567") == "MSCU1234567"
    assert normalize_party_name("HansTech GmbH") == "HANSTECH"

    d_iso = normalize_date("2026-11-15")
    assert d_iso and not d_iso.ambiguous and d_iso.iso_date.isoformat() == "2026-11-15"
    d_ambig = normalize_date("05/06/2026")
    assert d_ambig and d_ambig.ambiguous and d_ambig.iso_date is None


def test_demo_001_expected_findings():
    bundle = ShipmentBundle(
        shipment_id="DEMO-001",
        reference_number="DEMO-001",
        direction="import",
        origin_country="Germany",
        destination_country="India",
        shipment_date="2026-11-18",
        jurisdiction="IN",
        required_documents=["commercial_invoice", "packing_list", "bill_of_lading", "certificate_of_origin"],
        quantity_tolerance_pct=0.0,
        weight_tolerance_pct=2.0,
        present_document_types={"commercial_invoice", "packing_list", "bill_of_lading", "certificate_of_origin"},
        documents_by_type={
            "commercial_invoice": [
                _snap("commercial_invoice", "item_quantity", "1000", "units"),
                _snap("commercial_invoice", "country_of_origin", "Germany"),
                _snap("commercial_invoice", "hs_code", "84821090"),
                _snap("commercial_invoice", "invoice_date", "2026-11-15"),
            ],
            "packing_list": [
                _snap("packing_list", "item_quantity", "950", "units"),
                _snap("packing_list", "gross_weight", "1050", "kg"),
                _snap("packing_list", "net_weight", "1000", "kg"),
                _snap("packing_list", "container_number", "MSCU1234567"),
            ],
            "bill_of_lading": [
                _snap("bill_of_lading", "gross_weight", "1050", "kg"),
                _snap("bill_of_lading", "container_number", "MSCU1234567"),
                _snap("bill_of_lading", "shipment_date", "2026-11-18"),
            ],
            "certificate_of_origin": [
                _snap("certificate_of_origin", "country_of_origin", "Vietnam"),
                _snap("certificate_of_origin", "certificate_expiry_date", "2027-11-14"),
            ],
        },
    )
    results = {r.rule.code: r for r in execute_all_rules(bundle)}
    assert results["R1"].status == RuleStatus.PASS
    assert results["R2"].status == RuleStatus.FAIL
    assert results["R3"].status == RuleStatus.FAIL
    assert results["R3"].findings[0].absolute_difference == "50 units"
    assert results["R3"].findings[0].relative_difference == "5%"
    assert results["R4"].status == RuleStatus.PASS
    assert results["R5"].status == RuleStatus.PASS
    assert results["R6"].status == RuleStatus.PASS
    assert results["R9"].status == RuleStatus.PASS
    assert results["R10"].status == RuleStatus.PASS

    risk = calculate_risk_score(list(results.values()))
    assert risk.overall_result == "FAIL"
    assert risk.internal_review_score is not None and risk.internal_review_score > 0


@pytest.mark.parametrize(
    "inv_qty,pl_qty,inv_orig,coo_orig,exp_r3,exp_r2",
    [
        ("500", "500", "India", "IN", RuleStatus.PASS, RuleStatus.PASS),          # C1
        ("500", "450", "Germany", "DE", RuleStatus.FAIL, RuleStatus.PASS),        # C2
        ("250", "250", "Germany", "China", RuleStatus.PASS, RuleStatus.FAIL),     # C3
        ("1200", "1000", "Japan", "Thailand", RuleStatus.FAIL, RuleStatus.FAIL),  # C4
        ("300", None, "India", "India", RuleStatus.REVIEW, RuleStatus.PASS),      # C5
        ("300", "300", "Deutschland", None, RuleStatus.PASS, RuleStatus.REVIEW),  # C6
    ],
)
def test_six_reference_cases(inv_qty, pl_qty, inv_orig, coo_orig, exp_r3, exp_r2):
    docs: dict[str, list[DocumentFieldSnapshot]] = {
        "commercial_invoice": [],
        "packing_list": [],
        "certificate_of_origin": [],
    }
    if inv_qty:
        docs["commercial_invoice"].append(_snap("commercial_invoice", "item_quantity", inv_qty, "units"))
    if pl_qty:
        docs["packing_list"].append(_snap("packing_list", "item_quantity", pl_qty, "units"))
    if inv_orig:
        docs["commercial_invoice"].append(_snap("commercial_invoice", "country_of_origin", inv_orig))
    if coo_orig:
        docs["certificate_of_origin"].append(_snap("certificate_of_origin", "country_of_origin", coo_orig))

    bundle = ShipmentBundle(
        shipment_id="CASE",
        reference_number="CASE",
        direction="import",
        origin_country=inv_orig,
        destination_country="IN",
        shipment_date="2026-12-01",
        jurisdiction="IN",
        required_documents=["commercial_invoice", "packing_list", "certificate_of_origin"],
        quantity_tolerance_pct=0.0,
        weight_tolerance_pct=2.0,
        present_document_types={"commercial_invoice", "packing_list", "certificate_of_origin"},
        documents_by_type=docs,
    )
    res = {r.rule.code: r.status for r in execute_all_rules(bundle)}
    assert res["R3"] == exp_r3
    assert res["R2"] == exp_r2


def test_rules_edge_cases_r4_r5_r6_r7_r8_r9_r10():
    bundle = ShipmentBundle(
        shipment_id="EDGE",
        reference_number="EDGE",
        direction="import",
        origin_country="DE",
        destination_country="IN",
        shipment_date="2026-11-20",
        jurisdiction="IN",
        required_documents=["commercial_invoice"],
        quantity_tolerance_pct=0.0,
        weight_tolerance_pct=2.0,
        present_document_types={"commercial_invoice", "packing_list", "certificate_of_origin"},
        documents_by_type={
            "commercial_invoice": [
                _snap("commercial_invoice", "item_quantity", "100", "pieces"),
                _snap("commercial_invoice", "hs_code", "123"),  # invalid < 6 digits
                _snap("commercial_invoice", "product_description", "Steel CNC Precision Bearings"),
                _snap("commercial_invoice", "exporter_name", "Alpha Exports GmbH"),
                _snap("commercial_invoice", "invoice_date", "2026-12-15"),  # > 7d after shipment
            ],
            "packing_list": [
                _snap("packing_list", "item_quantity", "100", "cartons"),  # unit conflict
                _snap("packing_list", "gross_weight", "500", "kg"),
                _snap("packing_list", "net_weight", "550", "kg"),  # net > gross -> FAIL
                _snap("packing_list", "product_description", "Plastic Toy Figurines"),
                _snap("packing_list", "exporter_name", "Completely Different Corp"),
                _snap("packing_list", "container_number", "BAD123"),  # invalid ISO 6346
                _snap("packing_list", "shipment_date", "2026-11-20"),
            ],
            "certificate_of_origin": [
                _snap("certificate_of_origin", "certificate_expiry_date", "2026-10-01"),  # expired
            ],
        },
    )
    res = {r.rule.code: r.status for r in execute_all_rules(bundle)}
    assert res["R3"] == RuleStatus.REVIEW
    assert res["R4"] == RuleStatus.FAIL
    assert res["R5"] == RuleStatus.FAIL
    assert res["R6"] == RuleStatus.FAIL
    assert res["R7"] == RuleStatus.REVIEW
    assert res["R8"] == RuleStatus.FAIL
    assert res["R9"] == RuleStatus.FAIL
    assert res["R10"] == RuleStatus.REVIEW
