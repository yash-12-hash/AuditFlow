from datetime import datetime

from pydantic import BaseModel


class ExtractedFieldResponse(BaseModel):
    id: str
    field_name: str
    line_item_index: int | None
    raw_value: str | None
    normalized_value: str | None
    unit: str | None
    source_page: int | None
    bounding_box: dict | None
    supporting_text: str | None
    extraction_method: str
    confidence: float | None
    confidence_type: str
    review_status: str
    evidence_verified: bool

    model_config = {"from_attributes": True}


class DocumentVersionResponse(BaseModel):
    id: str
    version_number: int
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    page_count: int
    extraction_status: str
    extraction_method: str | None
    extraction_error: str | None
    is_current: bool
    correction_note: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentResponse(BaseModel):
    id: str
    shipment_id: str
    document_type: str
    predicted_type: str | None
    classification_method: str | None
    classification_confidence: float | None
    classification_uncertainty: str | None
    classification_evidence: str | None
    manual_override: bool
    current_version_number: int
    processing_status: str
    created_at: datetime
    updated_at: datetime
    versions: list[DocumentVersionResponse] = []

    model_config = {"from_attributes": True}


class DocumentClassifyOverride(BaseModel):
    document_type: str


class ExtractedFieldUpdate(BaseModel):
    raw_value: str | None = None
    normalized_value: str | None = None
    unit: str | None = None
    review_status: str = "confirmed"
