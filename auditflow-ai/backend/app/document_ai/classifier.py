import re
from dataclasses import dataclass

from app.models.document import DocumentType


@dataclass
class ClassificationResult:
    predicted_type: str
    method: str
    confidence: float
    uncertainty: str  # low, medium, high
    evidence: str
    warnings: list[str]
    requires_review: bool


_DOC_PATTERNS: dict[str, list[tuple[str, float]]] = {
    DocumentType.COMMERCIAL_INVOICE.value: [
        (r"\bcommercial\s+invoice\b", 0.65),
        (r"\btax\s+invoice\b", 0.5),
        (r"\binvoice\s+(no|number|#)\b", 0.25),
        (r"\btotal\s+(invoice\s+)?(amount|value)\b", 0.2),
        (r"\bunit\s+price\b", 0.15),
    ],
    DocumentType.PACKING_LIST.value: [
        (r"\bpacking\s+list\b", 0.7),
        (r"\bgross\s+weight\b", 0.2),
        (r"\bnet\s+weight\b", 0.2),
        (r"\bnumber\s+of\s+packages\b|\bpackage\s+count\b|\bcartons\b", 0.15),
    ],
    DocumentType.BILL_OF_LADING.value: [
        (r"\bbill\s+of\s+lading\b", 0.75),
        (r"\bport\s+of\s+loading\b", 0.2),
        (r"\bport\s+of\s+discharge\b", 0.2),
        (r"\bvessel\b|\bcontainer\s+no\b|\bb/l\s+no\b", 0.15),
    ],
    DocumentType.CERTIFICATE_OF_ORIGIN.value: [
        (r"\bcertificate\s+of\s+origin\b", 0.8),
        (r"\bcountry\s+of\s+origin\b", 0.2),
        (r"\bchamber\s+of\s+commerce\b|\bissuing\s+authority\b", 0.15),
    ],
    DocumentType.AIR_WAYBILL.value: [
        (r"\bair\s+waybill\b|\bawb\s+no\b", 0.75),
        (r"\bairport\s+of\s+departure\b|\biata\b", 0.2),
    ],
    DocumentType.INSURANCE_CERTIFICATE.value: [
        (r"\binsurance\s+certificate\b|\bmarine\s+insurance\b", 0.75),
        (r"\bpolicy\s+(no|number)\b|\binsured\s+value\b", 0.2),
    ],
    DocumentType.SHIPPING_BILL.value: [
        (r"\bshipping\s+bill\b", 0.75),
        (r"\bicegate\b|\bcustoms\s+station\b", 0.2),
    ],
    DocumentType.BILL_OF_ENTRY.value: [
        (r"\bbill\s+of\s+entry\b", 0.75),
        (r"\bicegate\b|\bcustoms\s+duty\b", 0.2),
    ],
    DocumentType.PURCHASE_ORDER.value: [
        (r"\bpurchase\s+order\b|\bp\.o\.\s+no\b", 0.75),
    ],
}


def classify_document_text(text: str, filename: str = "") -> ClassificationResult:
    """Classify a trade document using title, pattern, and filename heuristics."""
    combined = f"{filename}\n{text[:6000]}".lower()
    scores: dict[str, float] = {}
    matched_terms: dict[str, list[str]] = {}

    for doc_type, patterns in _DOC_PATTERNS.items():
        score = 0.0
        hits: list[str] = []
        for pattern, weight in patterns:
            m = re.search(pattern, combined, re.IGNORECASE)
            if m:
                score += weight
                hits.append(m.group(0))
        if score > 0:
            scores[doc_type] = min(score, 0.99)
            matched_terms[doc_type] = hits

    if not scores:
        return ClassificationResult(
            predicted_type=DocumentType.UNKNOWN.value,
            method="heuristic_pattern",
            confidence=0.0,
            uncertainty="high",
            evidence="No recognizable trade document header or structural keywords found.",
            warnings=[
                "Document type could not be determined automatically; human review required."
            ],
            requires_review=True,
        )

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    best_type, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = best_score - second_score

    warnings: list[str] = []
    if best_score < 0.55 or margin < 0.15:
        uncertainty = "high" if best_score < 0.4 else "medium"
        requires_review = True
        warnings.append(
            "Classification confidence is below auto-accept threshold; verify document type."
        )
    else:
        uncertainty = "low"
        requires_review = False

    evidence = f"Matched patterns for {best_type}: {', '.join(matched_terms.get(best_type, []))}"
    return ClassificationResult(
        predicted_type=best_type,
        method="heuristic_pattern",
        confidence=round(best_score, 3),
        uncertainty=uncertainty,
        evidence=evidence,
        warnings=warnings,
        requires_review=requires_review,
    )
