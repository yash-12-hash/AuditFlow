from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RuleDefinition:
    code: str
    name: str
    category: str
    description: str
    version: str
    rule_kind: str  # internal_consistency | regulatory_format
    required_fields: list[str]
    comparison_method: str
    default_tolerance: dict[str, Any]
    severity: str
    rationale: str


RULE_CATALOGUE: list[RuleDefinition] = [
    RuleDefinition(
        code="R1",
        name="Document Completeness",
        category="completeness",
        description="Verify that required trade documents and mandatory header fields are present per the verification profile.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["invoice_number", "exporter_name", "importer_name"],
        comparison_method="profile_presence_check",
        default_tolerance={},
        severity="high",
        rationale="Pre-filing review requires all core documents in the selected profile to be uploaded and parsed.",
    ),
    RuleDefinition(
        code="R2",
        name="Country-of-Origin Consistency",
        category="origin",
        description="Compare country of origin across applicable documents (Commercial Invoice, Certificate of Origin, Packing List) without mixing with dispatch/destination.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["country_of_origin"],
        comparison_method="normalized_iso_country_equality",
        default_tolerance={},
        severity="high",
        rationale="Inconsistent country of origin across invoice and certificate of origin triggers customs scrutiny.",
    ),
    RuleDefinition(
        code="R3",
        name="Quantity Reconciliation",
        category="quantity",
        description="Compare item quantities across Commercial Invoice and Packing List using normalized units and configured tolerance.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["item_quantity"],
        comparison_method="decimal_relative_difference",
        default_tolerance={"relative_pct": 0.0},
        severity="critical",
        rationale="Quantity discrepancies between invoice and packing list cause assessment and clearance holds.",
    ),
    RuleDefinition(
        code="R4",
        name="Weight Reconciliation",
        category="weight",
        description="Compare gross and net weights across Packing List and Bill of Lading in normalized kg, and verify net weight <= gross weight.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["gross_weight", "net_weight"],
        comparison_method="normalized_kg_tolerance",
        default_tolerance={"relative_pct": 2.0},
        severity="high",
        rationale="Gross/net weight mismatches or net exceeding gross indicate packing or documentation errors.",
    ),
    RuleDefinition(
        code="R5",
        name="Certificate Date and Validity",
        category="validity",
        description="Validate certificate issue and expiry dates against shipment date when available.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["certificate_issue_date", "certificate_expiry_date"],
        comparison_method="date_validity_window",
        default_tolerance={},
        severity="high",
        rationale="Expired certificates are invalid for preferential or regulatory pre-filing submission.",
    ),
    RuleDefinition(
        code="R6",
        name="HS Code Presence and Format",
        category="classification",
        description="Verify HS/tariff code presence and format (6 to 10 digits per configured jurisdiction profile).",
        version="1.0.0",
        rule_kind="regulatory_format",
        required_fields=["hs_code"],
        comparison_method="regex_hs_format_and_cross_doc_match",
        default_tolerance={},
        severity="medium",
        rationale="Checks structural HS code presence and format; does not certify legal tariff classification.",
    ),
    RuleDefinition(
        code="R7",
        name="Product Description Consistency",
        category="product",
        description="Compare product descriptions across applicable documents using controlled lexical similarity.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["product_description"],
        comparison_method="token_jaccard_similarity",
        default_tolerance={"min_similarity": 0.45},
        severity="medium",
        rationale="Materially divergent goods descriptions across invoice, packing list, and B/L require human review.",
    ),
    RuleDefinition(
        code="R8",
        name="Party Consistency",
        category="parties",
        description="Compare exporter/consignor and importer/consignee names across documents respecting party roles.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["exporter_name", "importer_name"],
        comparison_method="normalized_party_similarity",
        default_tolerance={"min_similarity": 0.6},
        severity="high",
        rationale="Mismatched exporter or importer identities across trade documents cause filing rejections.",
    ),
    RuleDefinition(
        code="R9",
        name="Container and Transport Identifier Consistency",
        category="transport",
        description="Compare container numbers (ISO 6346 format) and transport identifiers (B/L, AWB) across documents.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["container_number", "transport_id"],
        comparison_method="identifier_equality_and_iso6346",
        default_tolerance={},
        severity="medium",
        rationale="Transport and container ID mismatches prevent manifest reconciliation.",
    ),
    RuleDefinition(
        code="R10",
        name="Date Chronology",
        category="chronology",
        description="Evaluate chronological ordering of invoice, certificate issue, and shipment dates with configurable context.",
        version="1.0.0",
        rule_kind="internal_consistency",
        required_fields=["invoice_date", "shipment_date"],
        comparison_method="configurable_chronology",
        default_tolerance={"max_invoice_after_shipment_days": 7},
        severity="low",
        rationale="Unusual date sequences (e.g., certificate issued after expiry or invoice far after shipment) warrant review.",
    ),
]
