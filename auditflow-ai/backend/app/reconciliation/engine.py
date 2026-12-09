from dataclasses import dataclass, field
from typing import Any


@dataclass
class DocumentFieldSnapshot:
    document_id: str
    document_version_id: str
    document_type: str
    filename: str
    field_name: str
    raw_value: str | None
    normalized_value: str | None
    unit: str | None
    source_page: int | None
    bounding_box: dict[str, Any] | None
    supporting_text: str | None
    confidence: float | None
    review_status: str


@dataclass
class ShipmentBundle:
    shipment_id: str
    reference_number: str
    direction: str
    origin_country: str | None
    destination_country: str | None
    shipment_date: str | None
    jurisdiction: str
    required_documents: list[str]
    quantity_tolerance_pct: float
    weight_tolerance_pct: float
    documents_by_type: dict[str, list[DocumentFieldSnapshot]] = field(default_factory=dict)
    present_document_types: set[str] = field(default_factory=set)

    def get_fields(self, doc_type: str, field_name: str) -> list[DocumentFieldSnapshot]:
        return [f for f in self.documents_by_type.get(doc_type, []) if f.field_name == field_name]

    def get_all_fields_named(self, field_name: str) -> list[DocumentFieldSnapshot]:
        result: list[DocumentFieldSnapshot] = []
        for fields in self.documents_by_type.values():
            for f in fields:
                if f.field_name == field_name:
                    result.append(f)
        return result
