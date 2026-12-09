import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from app.models.verification import RuleStatus
from app.normalization.normalizer import (
    normalize_country,
    normalize_date,
    normalize_identifier,
    normalize_party_name,
    normalize_quantity_unit,
    normalize_weight_to_kg,
    parse_decimal,
)
from app.reconciliation.engine import DocumentFieldSnapshot, ShipmentBundle
from app.rules.catalogue import RULE_CATALOGUE, RuleDefinition


@dataclass
class EvidenceItem:
    document_id: str
    document_version_id: str
    document_type: str
    field_name: str
    page_number: int | None
    bounding_box: dict[str, Any] | None
    supporting_text: str | None
    raw_value: str | None
    normalized_value: str | None


@dataclass
class FindingDraft:
    rule_code: str
    rule_version: str
    category: str
    severity: str
    title: str
    expected_value: str | None
    observed_value: str | None
    absolute_difference: str | None
    relative_difference: str | None
    explanation: str
    suggested_action: str
    evidence: list[EvidenceItem] = field(default_factory=list)


@dataclass
class RuleExecutionOutput:
    rule: RuleDefinition
    status: RuleStatus
    explanation: str
    details: dict[str, Any] = field(default_factory=dict)
    findings: list[FindingDraft] = field(default_factory=list)


def _fmt_dec(d: Decimal) -> str:
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def _to_evidence(snap: DocumentFieldSnapshot) -> EvidenceItem:
    return EvidenceItem(
        document_id=snap.document_id,
        document_version_id=snap.document_version_id,
        document_type=snap.document_type,
        field_name=snap.field_name,
        page_number=snap.source_page,
        bounding_box=snap.bounding_box,
        supporting_text=snap.supporting_text,
        raw_value=snap.raw_value,
        normalized_value=snap.normalized_value,
    )


def _jaccard_tokens(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]+", a.lower()))
    tb = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _eval_r1(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    missing_docs = [d for d in bundle.required_documents if d not in bundle.present_document_types]
    if missing_docs:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity=rule.severity,
            title="Required trade documents missing from shipment",
            expected_value=", ".join(bundle.required_documents),
            observed_value=", ".join(sorted(bundle.present_document_types)) or "None",
            absolute_difference=f"{len(missing_docs)} missing document(s)",
            relative_difference=None,
            explanation=f"Missing required document type(s): {', '.join(missing_docs)}.",
            suggested_action="Upload the missing trade document(s) or adjust the verification profile if inapplicable.",
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=finding.explanation,
            details={"missing_documents": missing_docs},
            findings=[finding],
        )
    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="All required documents in the verification profile are present.",
        details={"present_documents": sorted(bundle.present_document_types)},
    )


def _eval_r2(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    # Compare country_of_origin across Commercial Invoice, Certificate of Origin, Packing List
    applicable_types = ["commercial_invoice", "certificate_of_origin", "packing_list"]
    present_applicable = [t for t in applicable_types if t in bundle.present_document_types]
    if len(present_applicable) < 2:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Fewer than two origin-bearing documents are present for comparison.",
        )

    snaps: list[DocumentFieldSnapshot] = []
    missing_in_docs: list[str] = []
    for dt in present_applicable:
        fields = bundle.get_fields(dt, "country_of_origin")
        if fields and (fields[0].normalized_value or fields[0].raw_value):
            snaps.append(fields[0])
        elif dt in {"commercial_invoice", "certificate_of_origin"}:
            missing_in_docs.append(dt)

    if missing_in_docs:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity="medium",
            title="Country of origin missing in applicable document",
            expected_value="Country of origin present in invoice and certificate of origin",
            observed_value=f"Missing in: {', '.join(missing_in_docs)}",
            absolute_difference=None,
            relative_difference=None,
            explanation=f"Country of origin could not be verified because it is missing in {', '.join(missing_in_docs)}.",
            suggested_action="Inspect the source document and enter or confirm the country of origin.",
            evidence=[_to_evidence(s) for s in snaps],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation=finding.explanation,
            findings=[finding],
        )

    if len(snaps) < 2:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Insufficient country-of-origin fields extracted for comparison.",
        )

    norm_vals = {(normalize_country(s.normalized_value or s.raw_value) or "UNKNOWN") for s in snaps}
    if len(norm_vals) > 1:
        expected = snaps[0]
        observed = snaps[1]
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity=rule.severity,
            title="Country-of-origin mismatch across documents",
            expected_value=f"{expected.document_type}: {expected.raw_value} ({normalize_country(expected.raw_value)})",
            observed_value=f"{observed.document_type}: {observed.raw_value} ({normalize_country(observed.raw_value)})",
            absolute_difference="Origin conflict",
            relative_difference=None,
            explanation=(
                f"{expected.document_type} states origin '{expected.raw_value}', whereas "
                f"{observed.document_type} states '{observed.raw_value}'. Origin discrepancy requires human review."
            ),
            suggested_action="Verify the true country of origin with the exporter/chamber of commerce and submit a corrected document.",
            evidence=[_to_evidence(s) for s in snaps],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=finding.explanation,
            findings=[finding],
        )

    # Check low confidence
    if any((s.confidence or 1.0) < 0.65 for s in snaps):
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation="Country of origin values match, but extraction confidence is below threshold.",
        )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation=f"Country of origin is consistent across {len(snaps)} document(s): {next(iter(norm_vals))}.",
    )


def _eval_r3(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    inv_present = "commercial_invoice" in bundle.present_document_types
    pl_present = "packing_list" in bundle.present_document_types
    if not (inv_present and pl_present):
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Both Commercial Invoice and Packing List are required for quantity reconciliation.",
        )

    inv_qty_fields = bundle.get_fields("commercial_invoice", "item_quantity")
    pl_qty_fields = bundle.get_fields("packing_list", "item_quantity")

    if not inv_qty_fields or not pl_qty_fields:
        missing_side = []
        if not inv_qty_fields:
            missing_side.append("commercial_invoice")
        if not pl_qty_fields:
            missing_side.append("packing_list")
        ev = [_to_evidence(s) for s in (inv_qty_fields + pl_qty_fields)]
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity="medium",
            title="Item quantity missing for reconciliation",
            expected_value="Quantity on both Commercial Invoice and Packing List",
            observed_value=f"Missing in: {', '.join(missing_side)}",
            absolute_difference=None,
            relative_difference=None,
            explanation=f"Quantity reconciliation requires human review because item quantity is missing in {', '.join(missing_side)}.",
            suggested_action="Confirm item quantities on both documents.",
            evidence=ev,
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation=finding.explanation,
            findings=[finding],
        )

    inv_snap = inv_qty_fields[0]
    pl_snap = pl_qty_fields[0]
    inv_dec = parse_decimal(inv_snap.normalized_value or inv_snap.raw_value)
    pl_dec = parse_decimal(pl_snap.normalized_value or pl_snap.raw_value)
    if inv_dec is None or pl_dec is None:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation="Extracted quantity could not be parsed as a valid decimal number.",
        )

    inv_unit = normalize_quantity_unit(inv_snap.unit)
    pl_unit = normalize_quantity_unit(pl_snap.unit)
    if inv_unit and pl_unit and inv_unit != pl_unit:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity="medium",
            title="Incompatible quantity units between invoice and packing list",
            expected_value=f"{inv_dec} {inv_unit}",
            observed_value=f"{pl_dec} {pl_unit}",
            absolute_difference=None,
            relative_difference=None,
            explanation=f"Cannot compare {inv_dec} {inv_unit} with {pl_dec} {pl_unit} without a verified unit conversion factor.",
            suggested_action="Verify unit conversion between pieces/units and cartons/packages.",
            evidence=[_to_evidence(inv_snap), _to_evidence(pl_snap)],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation=finding.explanation,
            findings=[finding],
        )

    abs_diff = abs(inv_dec - pl_dec)
    if inv_dec == Decimal("0"):
        rel_pct = Decimal("100") if pl_dec != Decimal("0") else Decimal("0")
    else:
        rel_pct = ((abs_diff / abs(inv_dec)) * Decimal("100")).quantize(Decimal("0.01"))

    tolerance_pct = Decimal(str(bundle.quantity_tolerance_pct))
    unit_label = inv_unit or pl_unit or "units"

    if rel_pct > tolerance_pct:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity=rule.severity,
            title="Quantity mismatch between Commercial Invoice and Packing List",
            expected_value=f"{_fmt_dec(inv_dec)} {unit_label} (Commercial Invoice)",
            observed_value=f"{_fmt_dec(pl_dec)} {unit_label} (Packing List)",
            absolute_difference=f"{_fmt_dec(abs_diff)} {unit_label}",
            relative_difference=f"{_fmt_dec(rel_pct)}%",
            explanation=(
                f"Commercial Invoice states {_fmt_dec(inv_dec)} {unit_label} while Packing List states "
                f"{_fmt_dec(pl_dec)} {unit_label}. Absolute difference: {_fmt_dec(abs_diff)} {unit_label}; "
                f"Relative difference: {_fmt_dec(rel_pct)}% (invoice quantity denominator)."
            ),
            suggested_action="Verify the quantities against the actual shipment and submit a corrected document if necessary.",
            evidence=[_to_evidence(inv_snap), _to_evidence(pl_snap)],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=finding.explanation,
            details={"absolute_diff": str(abs_diff), "relative_pct": str(rel_pct)},
            findings=[finding],
        )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation=f"Quantities match within tolerance: {_fmt_dec(inv_dec)} {unit_label}.",
    )


def _eval_r4(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    gross_snaps = bundle.get_all_fields_named("gross_weight")
    net_snaps = bundle.get_all_fields_named("net_weight")
    if not gross_snaps and not net_snaps:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="No gross or net weight fields found in uploaded documents.",
        )

    findings: list[FindingDraft] = []
    # Check net > gross within same document
    by_doc: dict[str, dict[str, DocumentFieldSnapshot]] = {}
    for s in gross_snaps + net_snaps:
        by_doc.setdefault(s.document_id, {})[s.field_name] = s

    for _doc_id, pair in by_doc.items():
        if "gross_weight" in pair and "net_weight" in pair:
            g_kg, _ = normalize_weight_to_kg(
                pair["gross_weight"].raw_value, pair["gross_weight"].unit
            )
            n_kg, _ = normalize_weight_to_kg(pair["net_weight"].raw_value, pair["net_weight"].unit)
            if g_kg is not None and n_kg is not None and n_kg > g_kg:
                findings.append(
                    FindingDraft(
                        rule_code=rule.code,
                        rule_version=rule.version,
                        category=rule.category,
                        severity=rule.severity,
                        title="Net weight exceeds gross weight",
                        expected_value=f"Net weight <= Gross weight ({g_kg} kg)",
                        observed_value=f"Net weight: {n_kg} kg",
                        absolute_difference=f"{(n_kg - g_kg).normalize()} kg",
                        relative_difference=None,
                        explanation=f"In {pair['gross_weight'].document_type}, net weight ({n_kg} kg) exceeds gross weight ({g_kg} kg).",
                        suggested_action="Correct the gross/net weight figures in the affected document.",
                        evidence=[
                            _to_evidence(pair["gross_weight"]),
                            _to_evidence(pair["net_weight"]),
                        ],
                    )
                )

    # Cross-doc gross weight comparison
    if len(gross_snaps) >= 2:
        g0_kg, _ = normalize_weight_to_kg(gross_snaps[0].raw_value, gross_snaps[0].unit)
        g1_kg, _ = normalize_weight_to_kg(gross_snaps[1].raw_value, gross_snaps[1].unit)
        if g0_kg is not None and g1_kg is not None and g0_kg > Decimal("0"):
            diff = abs(g0_kg - g1_kg)
            rel = ((diff / g0_kg) * Decimal("100")).quantize(Decimal("0.01"))
            if rel > Decimal(str(bundle.weight_tolerance_pct)):
                findings.append(
                    FindingDraft(
                        rule_code=rule.code,
                        rule_version=rule.version,
                        category=rule.category,
                        severity=rule.severity,
                        title="Gross weight discrepancy across documents",
                        expected_value=f"{g0_kg} kg ({gross_snaps[0].document_type})",
                        observed_value=f"{g1_kg} kg ({gross_snaps[1].document_type})",
                        absolute_difference=f"{diff.normalize()} kg",
                        relative_difference=f"{rel.normalize()}%",
                        explanation=f"Gross weight differs by {diff.normalize()} kg ({rel.normalize()}%) between {gross_snaps[0].document_type} and {gross_snaps[1].document_type}.",
                        suggested_action="Reconcile weight declarations across packing list and transport document.",
                        evidence=[_to_evidence(gross_snaps[0]), _to_evidence(gross_snaps[1])],
                    )
                )

    if findings:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=findings[0].explanation,
            findings=findings,
        )
    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Weight values are consistent and within configured tolerance.",
    )


def _eval_r5(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    expiry_snaps = bundle.get_all_fields_named("certificate_expiry_date")
    issue_snaps = bundle.get_all_fields_named("certificate_issue_date")
    if not expiry_snaps and not issue_snaps:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="No certificate issue or expiry dates present.",
        )

    ref_date = date.today()
    if bundle.shipment_date:
        parsed_ship = normalize_date(bundle.shipment_date)
        if parsed_ship and parsed_ship.iso_date:
            ref_date = parsed_ship.iso_date

    for exp in expiry_snaps:
        parsed_exp = normalize_date(exp.raw_value)
        if parsed_exp and parsed_exp.ambiguous:
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.REVIEW,
                explanation=f"Ambiguous certificate expiry date format: '{exp.raw_value}'.",
            )
        if parsed_exp and parsed_exp.iso_date and parsed_exp.iso_date < ref_date:
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="Certificate expired prior to shipment/reference date",
                expected_value=f"Expiry >= {ref_date.isoformat()}",
                observed_value=parsed_exp.iso_date.isoformat(),
                absolute_difference=f"{(ref_date - parsed_exp.iso_date).days} day(s) expired",
                relative_difference=None,
                explanation=f"Certificate expiry date ({parsed_exp.iso_date.isoformat()}) is earlier than reference date ({ref_date.isoformat()}).",
                suggested_action="Obtain and upload a renewed valid certificate.",
                evidence=[_to_evidence(exp)],
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.FAIL,
                explanation=finding.explanation,
                findings=[finding],
            )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Certificate dates are valid relative to the shipment reference date.",
    )


def _eval_r6(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    hs_snaps = bundle.get_all_fields_named("hs_code")
    if not hs_snaps:
        if "commercial_invoice" in bundle.present_document_types:
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="HS code missing from shipment documents",
                expected_value="6 to 10 digit HS/ITC-HS code",
                observed_value="Missing",
                absolute_difference=None,
                relative_difference=None,
                explanation="No HS tariff code was detected in the Commercial Invoice or supporting documents.",
                suggested_action="Verify and add the applicable HS code (note: format check only, not legal tariff validation).",
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.REVIEW,
                explanation=finding.explanation,
                findings=[finding],
            )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="No Commercial Invoice present to check HS code.",
        )

    invalid_snaps = []
    normalized_codes = set()
    for s in hs_snaps:
        digits = re.sub(r"[^0-9]", "", s.raw_value or "")
        if not (6 <= len(digits) <= 10):
            invalid_snaps.append(s)
        else:
            normalized_codes.add(digits[:6])

    if invalid_snaps:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity=rule.severity,
            title="Invalid HS code format",
            expected_value="6-10 numeric digits",
            observed_value=invalid_snaps[0].raw_value,
            absolute_difference=None,
            relative_difference=None,
            explanation=f"HS code '{invalid_snaps[0].raw_value}' does not match standard 6-10 digit HS format.",
            suggested_action="Correct the HS code format in the source document.",
            evidence=[_to_evidence(s) for s in invalid_snaps],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=finding.explanation,
            findings=[finding],
        )

    if len(normalized_codes) > 1:
        finding = FindingDraft(
            rule_code=rule.code,
            rule_version=rule.version,
            category=rule.category,
            severity="high",
            title="HS code prefix mismatch across documents",
            expected_value=hs_snaps[0].raw_value,
            observed_value=hs_snaps[1].raw_value,
            absolute_difference=None,
            relative_difference=None,
            explanation=f"6-digit HS heading differs across documents: {', '.join(sorted(normalized_codes))}.",
            suggested_action="Reconcile tariff codes across documents.",
            evidence=[_to_evidence(s) for s in hs_snaps],
        )
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.FAIL,
            explanation=finding.explanation,
            findings=[finding],
        )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="HS code is present and conforms to 6-10 digit format (format check only).",
    )


def _eval_r7(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    desc_snaps = bundle.get_all_fields_named("product_description")
    if len(desc_snaps) < 2:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Fewer than two product descriptions available for cross-document comparison.",
        )

    base = desc_snaps[0]
    min_sim = rule.default_tolerance.get("min_similarity", 0.45)
    for other in desc_snaps[1:]:
        sim = _jaccard_tokens(base.raw_value or "", other.raw_value or "")
        if sim < min_sim:
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="Product description divergence requires review",
                expected_value=f"{base.document_type}: {base.raw_value}",
                observed_value=f"{other.document_type}: {other.raw_value}",
                absolute_difference=f"Jaccard similarity: {sim:.2f}",
                relative_difference=None,
                explanation=f"Product descriptions have low lexical similarity ({sim:.2f} < {min_sim}).",
                suggested_action="Review both descriptions to confirm they refer to the same goods.",
                evidence=[_to_evidence(base), _to_evidence(other)],
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.REVIEW,
                explanation=finding.explanation,
                findings=[finding],
            )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Product descriptions are lexically consistent across compared documents.",
    )


def _eval_r8(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    exporters = bundle.get_all_fields_named("exporter_name")
    importers = bundle.get_all_fields_named("importer_name")
    if len(exporters) < 2 and len(importers) < 2:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Fewer than two matching party-role fields available for comparison.",
        )

    for group_name, snaps in [("Exporter", exporters), ("Importer", importers)]:
        if len(snaps) >= 2:
            norm0 = normalize_party_name(snaps[0].raw_value) or ""
            for other in snaps[1:]:
                norm1 = normalize_party_name(other.raw_value) or ""
                if norm0 != norm1 and _jaccard_tokens(norm0, norm1) < 0.6:
                    finding = FindingDraft(
                        rule_code=rule.code,
                        rule_version=rule.version,
                        category=rule.category,
                        severity=rule.severity,
                        title=f"{group_name} party mismatch across documents",
                        expected_value=f"{snaps[0].document_type}: {snaps[0].raw_value}",
                        observed_value=f"{other.document_type}: {other.raw_value}",
                        absolute_difference="Party name conflict",
                        relative_difference=None,
                        explanation=f"{group_name} name differs between {snaps[0].document_type} and {other.document_type}.",
                        suggested_action=f"Verify the legal {group_name.lower()} name across all documents.",
                        evidence=[_to_evidence(snaps[0]), _to_evidence(other)],
                    )
                    return RuleExecutionOutput(
                        rule=rule,
                        status=RuleStatus.FAIL,
                        explanation=finding.explanation,
                        findings=[finding],
                    )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Exporter and importer details are consistent within their respective roles.",
    )


def _eval_r9(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    containers = bundle.get_all_fields_named("container_number")
    transports = bundle.get_all_fields_named("transport_id")
    if not containers and not transports:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="No container or transport identifiers found.",
        )

    for c in containers:
        norm = normalize_identifier(c.raw_value) or ""
        if not re.fullmatch(r"[A-Z]{4}[0-9]{7}", norm):
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="Invalid ISO 6346 container number format",
                expected_value="4 letters + 7 digits (e.g. MSCU1234567)",
                observed_value=c.raw_value,
                absolute_difference=None,
                relative_difference=None,
                explanation=f"Container number '{c.raw_value}' does not match ISO 6346 format.",
                suggested_action="Verify the container number on the Bill of Lading / Packing List.",
                evidence=[_to_evidence(c)],
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.FAIL,
                explanation=finding.explanation,
                findings=[finding],
            )

    if len(containers) >= 2:
        vals = {normalize_identifier(c.raw_value) for c in containers}
        if len(vals) > 1:
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="Container number mismatch across documents",
                expected_value=containers[0].raw_value,
                observed_value=containers[1].raw_value,
                absolute_difference="Identifier conflict",
                relative_difference=None,
                explanation="Container numbers do not match across shipment documents.",
                suggested_action="Reconcile container identifiers across packing list and B/L.",
                evidence=[_to_evidence(c) for c in containers],
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.FAIL,
                explanation=finding.explanation,
                findings=[finding],
            )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Container and transport identifiers are consistent.",
    )


def _eval_r10(rule: RuleDefinition, bundle: ShipmentBundle) -> RuleExecutionOutput:
    inv_dates = bundle.get_all_fields_named("invoice_date")
    ship_dates = bundle.get_all_fields_named("shipment_date")
    if not inv_dates or not ship_dates:
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.NOT_APPLICABLE,
            explanation="Both invoice date and shipment date are needed for chronology check.",
        )

    p_inv = normalize_date(inv_dates[0].raw_value)
    p_ship = normalize_date(ship_dates[0].raw_value)
    if (p_inv and p_inv.ambiguous) or (p_ship and p_ship.ambiguous):
        return RuleExecutionOutput(
            rule=rule,
            status=RuleStatus.REVIEW,
            explanation="Ambiguous date format detected; manual date confirmation required.",
        )

    if p_inv and p_ship and p_inv.iso_date and p_ship.iso_date:
        delta_days = (p_inv.iso_date - p_ship.iso_date).days
        max_after = rule.default_tolerance.get("max_invoice_after_shipment_days", 7)
        if delta_days > max_after:
            finding = FindingDraft(
                rule_code=rule.code,
                rule_version=rule.version,
                category=rule.category,
                severity=rule.severity,
                title="Invoice date is significantly later than shipment date",
                expected_value=f"Invoice date <= {p_ship.iso_date.isoformat()} (+{max_after}d)",
                observed_value=p_inv.iso_date.isoformat(),
                absolute_difference=f"{delta_days} day(s) after shipment",
                relative_difference=None,
                explanation=f"Invoice date ({p_inv.iso_date.isoformat()}) is {delta_days} days after shipment date ({p_ship.iso_date.isoformat()}).",
                suggested_action="Confirm commercial terms explaining post-shipment invoicing.",
                evidence=[_to_evidence(inv_dates[0]), _to_evidence(ship_dates[0])],
            )
            return RuleExecutionOutput(
                rule=rule,
                status=RuleStatus.REVIEW,
                explanation=finding.explanation,
                findings=[finding],
            )

    return RuleExecutionOutput(
        rule=rule,
        status=RuleStatus.PASS,
        explanation="Document dates satisfy configured chronological constraints.",
    )


_EVALUATORS = {
    "R1": _eval_r1,
    "R2": _eval_r2,
    "R3": _eval_r3,
    "R4": _eval_r4,
    "R5": _eval_r5,
    "R6": _eval_r6,
    "R7": _eval_r7,
    "R8": _eval_r8,
    "R9": _eval_r9,
    "R10": _eval_r10,
}


def execute_all_rules(bundle: ShipmentBundle) -> list[RuleExecutionOutput]:
    results: list[RuleExecutionOutput] = []
    for rule in RULE_CATALOGUE:
        fn = _EVALUATORS[rule.code]
        try:
            results.append(fn(rule, bundle))
        except Exception as exc:
            results.append(
                RuleExecutionOutput(
                    rule=rule,
                    status=RuleStatus.ERROR,
                    explanation=f"Rule execution error: {exc}",
                )
            )
    return results
