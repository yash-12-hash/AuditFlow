import re
from dataclasses import dataclass
from typing import Any

from app.ocr.extractor import ExtractedPageData


@dataclass
class ExtractedFieldCandidate:
    field_name: str
    raw_value: str | None
    unit: str | None
    source_page: int | None
    bounding_box: dict[str, Any] | None
    supporting_text: str | None
    extraction_method: str
    confidence: float | None
    confidence_type: str  # heuristic, model_provided, calibrated
    evidence_verified: bool
    line_item_index: int | None = None


_FIELD_PATTERNS: list[tuple[str, str, bool]] = [
    # (field_name, regex, has_unit_group)
    ("invoice_number", r"(?:invoice\s*(?:no\.?|number|#)\s*[:\-]?\s*)([A-Z0-9\-\/]{3,40})", False),
    (
        "invoice_date",
        r"(?:invoice\s*date\s*[:\-]?\s*)([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4}|[0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})",
        False,
    ),
    (
        "shipment_date",
        r"(?:(?:shipment\s*date|shipped\s*on\s*board|date\s*of\s*shipment)\s*[:\-]?\s*)([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4}|[0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})",
        False,
    ),
    (
        "certificate_issue_date",
        r"(?:(?:issue\s*date|date\s*of\s*issue)\s*[:\-]?\s*)([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
        False,
    ),
    (
        "certificate_expiry_date",
        r"(?:(?:expiry\s*date|valid\s*until|expiration\s*date)\s*[:\-]?\s*)([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
        False,
    ),
    (
        "shipment_reference",
        r"(?:shipment\s*ref(?:erence)?\.?\s*(?:no\.?)?\s*[:\-]?\s*)([A-Z0-9\-\/]{3,40})",
        False,
    ),
    ("exporter_name", r"(?:exporter(?:\s*name)?\s*[:\-]\s*)([^\n\r]{2,120})", False),
    ("importer_name", r"(?:importer(?:\s*name)?\s*[:\-]\s*)([^\n\r]{2,120})", False),
    ("consignor_name", r"(?:consignor(?:\s*name)?\s*[:\-]\s*)([^\n\r]{2,120})", False),
    ("consignee_name", r"(?:consignee(?:\s*name)?\s*[:\-]\s*)([^\n\r]{2,120})", False),
    (
        "product_description",
        r"(?:(?:product\s*description|description\s*of\s*goods)\s*[:\-]\s*)([^\n\r]{2,200})",
        False,
    ),
    (
        "hs_code",
        r"(?:(?:h\.?s\.?\s*code|tariff\s*code)\s*[:\-]?\s*)([0-9]{4,10}(?:\.[0-9]{2,4})?)",
        False,
    ),
    (
        "country_of_origin",
        r"(?:(?:country\s*of\s*origin|origin\s*country)\s*[:\-]\s*)([A-Za-z\s]{2,60}?)(?:\n|$|,)",
        False,
    ),
    (
        "destination_country",
        r"(?:(?:destination\s*country|country\s*of\s*destination)\s*[:\-]\s*)([A-Za-z\s]{2,60}?)(?:\n|$|,)",
        False,
    ),
    (
        "item_quantity",
        r"(?:(?:(?:total\s*)?quantity|qty)\s*[:\-]?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)\s*(units?|pcs|pieces|cartons?|boxes?|kg|kgs|mt|tonnes?)?",
        True,
    ),
    (
        "gross_weight",
        r"(?:gross\s*weight\s*[:\-]?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)\s*(kg|kgs|g|mt|tonnes?|lbs?)?",
        True,
    ),
    (
        "net_weight",
        r"(?:net\s*weight\s*[:\-]?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)\s*(kg|kgs|g|mt|tonnes?|lbs?)?",
        True,
    ),
    (
        "package_count",
        r"(?:(?:package\s*count|no\.?\s*of\s*packages|total\s*packages)\s*[:\-]?\s*)([0-9][0-9,]*)",
        False,
    ),
    (
        "unit_price",
        r"(?:unit\s*price\s*[:\-]?\s*(?:USD|EUR|INR|GBP|\$|€|₹)?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)",
        False,
    ),
    (
        "total_invoice_value",
        r"(?:total\s*(?:invoice\s*)?(?:value|amount)\s*[:\-]?\s*(?:USD|EUR|INR|GBP|\$|€|₹)?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)",
        False,
    ),
    (
        "currency",
        r"(?:currency\s*[:\-]?\s*|total\s*(?:invoice\s*)?(?:value|amount)\s*[:\-]?\s*)(USD|EUR|INR|GBP|JPY|AED|SGD)\b",
        False,
    ),
    ("container_number", r"(?:container\s*(?:no\.?|number)\s*[:\-]?\s*)([A-Z]{4}[0-9]{7})", False),
    (
        "transport_id",
        r"(?:b\/l\s*(?:no\.?|number)|awb\s*(?:no\.?|number)|voyage\s*(?:no\.?|number)|transport\s*id\s*[:\-]?\s*)([A-Z0-9\-\/]{4,40})",
        False,
    ),
]


def _find_bbox_for_value(value: str, word_boxes: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not value or not word_boxes:
        return None
    tokens = [t.lower().strip(",.:;") for t in value.split() if t.strip()]
    if not tokens:
        return None
    first = tokens[0]
    for box in word_boxes:
        txt = str(box.get("text", "")).lower().strip(",.:;")
        if first in txt or txt in first:
            coords = box.get("bbox")
            if coords and len(coords) == 4:
                return {"x0": coords[0], "y0": coords[1], "x1": coords[2], "y1": coords[3]}
    return None


def verify_evidence_in_pages(
    value: str | None, pages: list[ExtractedPageData]
) -> tuple[bool, int | None, str | None, dict[str, Any] | None]:
    """Verify that an extracted value is actually grounded in the document text."""
    if not value:
        return False, None, None, None
    needle = value.strip().lower()
    for page in pages:
        text_lower = page.raw_text.lower()
        idx = text_lower.find(needle)
        if idx != -1:
            start = max(0, idx - 40)
            end = min(len(page.raw_text), idx + len(value) + 40)
            snippet = page.raw_text[start:end].replace("\n", " ").strip()
            bbox = _find_bbox_for_value(value, page.word_boxes)
            return True, page.page_number, snippet, bbox
    return False, None, None, None


def extract_structured_fields(pages: list[ExtractedPageData]) -> list[ExtractedFieldCandidate]:
    """Extract structured trade fields deterministically from page text with bounding-box provenance."""
    candidates: list[ExtractedFieldCandidate] = []
    seen_fields: set[str] = set()

    for page in pages:
        for field_name, pattern, has_unit in _FIELD_PATTERNS:
            if field_name in seen_fields:
                continue
            match = re.search(pattern, page.raw_text, re.IGNORECASE)
            if match:
                raw_val = match.group(1).strip()
                unit = (
                    match.group(2).strip()
                    if has_unit and match.lastindex and match.lastindex >= 2 and match.group(2)
                    else None
                )
                start = max(0, match.start() - 25)
                end = min(len(page.raw_text), match.end() + 25)
                supporting = page.raw_text[start:end].replace("\n", " ").strip()
                bbox = _find_bbox_for_value(raw_val, page.word_boxes)
                conf = (
                    0.88
                    if page.extraction_source == "native_pdf"
                    else (page.ocr_quality_score or 0.72)
                )
                candidates.append(
                    ExtractedFieldCandidate(
                        field_name=field_name,
                        raw_value=raw_val,
                        unit=unit,
                        source_page=page.page_number,
                        bounding_box=bbox,
                        supporting_text=supporting,
                        extraction_method=f"pattern_{page.extraction_source}",
                        confidence=round(float(conf), 3),
                        confidence_type="heuristic",
                        evidence_verified=True,
                    )
                )
                seen_fields.add(field_name)

    return candidates
