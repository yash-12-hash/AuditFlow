import logging
import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.document_ai.classifier import classify_document_text
from app.document_ai.field_extractor import extract_structured_fields, verify_evidence_in_pages
from app.document_ai.providers import get_ai_provider
from app.models.auth import Organization
from app.models.document import (
    AIProviderRun,
    Document,
    DocumentPage,
    DocumentType,
    DocumentVersion,
    ExtractedField,
    ExtractionJob,
    ProcessingStatus,
)
from app.models.system import OrganizationSetting
from app.normalization.normalizer import normalize_field_value
from app.ocr.extractor import DocumentExtractionError, extract_document_pages
from app.services.audit import record_audit_event
from app.services.storage import LocalStorageService

logger = logging.getLogger(__name__)


def process_document_version(db: Session, version_id: str) -> ExtractionJob:
    """Execute full extraction pipeline for a DocumentVersion."""
    version = db.get(DocumentVersion, version_id)
    if not version:
        raise ValueError(f"DocumentVersion {version_id} not found")

    document = db.get(Document, version.document_id)
    org = db.get(Organization, version.organization_id)
    org_setting = (
        db.query(OrganizationSetting)
        .filter(OrganizationSetting.organization_id == version.organization_id)
        .first()
    )

    job = (
        db.query(ExtractionJob)
        .filter(ExtractionJob.document_version_id == version.id)
        .order_by(ExtractionJob.created_at.desc())
        .first()
    )
    if not job:
        job = ExtractionJob(
            organization_id=version.organization_id,
            document_version_id=version.id,
            status="running",
        )
        db.add(job)

    job.status = "running"
    job.attempts += 1
    job.started_at = datetime.now(UTC)
    version.extraction_status = ProcessingStatus.EXTRACTING.value
    if document:
        document.processing_status = ProcessingStatus.EXTRACTING.value
    db.commit()

    start_time = time.perf_counter()
    storage = LocalStorageService()

    try:
        file_path = storage.get_path(version.storage_key)
        pages = extract_document_pages(file_path, version.mime_type)
        version.page_count = len(pages)

        # Clear any prior pages/fields if re-running this version
        db.query(DocumentPage).filter(DocumentPage.document_version_id == version.id).delete()
        db.query(ExtractedField).filter(ExtractedField.document_version_id == version.id).delete()

        full_text_parts: list[str] = []
        sources_used: set[str] = set()
        for p in pages:
            full_text_parts.append(p.raw_text)
            sources_used.add(p.extraction_source)
            db.add(
                DocumentPage(
                    organization_id=version.organization_id,
                    document_version_id=version.id,
                    page_number=p.page_number,
                    width=p.width,
                    height=p.height,
                    raw_text=p.raw_text,
                    extraction_source=p.extraction_source,
                    ocr_quality_score=p.ocr_quality_score,
                    word_boxes=p.word_boxes,
                )
            )

        combined_text = "\n\n".join(full_text_parts)
        cls_result = classify_document_text(combined_text, version.original_filename)

        if document:
            document.predicted_type = cls_result.predicted_type
            document.classification_method = cls_result.method
            document.classification_confidence = cls_result.confidence
            document.classification_uncertainty = cls_result.uncertainty
            document.classification_evidence = cls_result.evidence
            if (
                not document.manual_override
                and document.document_type == DocumentType.UNKNOWN.value
            ):
                document.document_type = cls_result.predicted_type

        # Deterministic extraction
        candidates = extract_structured_fields(pages)
        found_names = {c.field_name for c in candidates}

        # Optional AI-assisted extraction if org authorized & configured
        ai_provider_name = org_setting.ai_provider if org_setting else "none"
        ai_authorized = bool(org and org.ai_processing_authorized)
        provider = get_ai_provider(ai_provider_name, authorized=ai_authorized)
        ai_res = provider.extract_fields(
            combined_text,
            document.document_type if document else cls_result.predicted_type,
        )
        db.add(
            AIProviderRun(
                organization_id=version.organization_id,
                document_version_id=version.id,
                provider=ai_res.provider,
                model_name=ai_res.model_name,
                prompt_hash=ai_res.prompt_hash,
                status=ai_res.status,
                latency_ms=ai_res.latency_ms,
                error_message=ai_res.error_message,
                output_valid=ai_res.data is not None,
            )
        )

        if ai_res.data:
            for ai_f in ai_res.data.fields:
                if not ai_f.raw_value or ai_f.field_name in found_names:
                    continue
                verified, pg, snippet, bbox = verify_evidence_in_pages(ai_f.raw_value, pages)
                norm_val, norm_unit = normalize_field_value(
                    ai_f.field_name, ai_f.raw_value, ai_f.unit
                )
                db.add(
                    ExtractedField(
                        organization_id=version.organization_id,
                        document_version_id=version.id,
                        field_name=ai_f.field_name,
                        raw_value=ai_f.raw_value,
                        normalized_value=norm_val,
                        unit=norm_unit,
                        source_page=pg,
                        bounding_box=bbox,
                        supporting_text=snippet or ai_f.supporting_text,
                        extraction_method=f"ai_{ai_res.provider}",
                        confidence=ai_f.confidence,
                        confidence_type="model_provided",
                        review_status="unverified" if not verified else "extracted",
                        evidence_verified=verified,
                    )
                )
                found_names.add(ai_f.field_name)

        for c in candidates:
            norm_val, norm_unit = normalize_field_value(c.field_name, c.raw_value, c.unit)
            db.add(
                ExtractedField(
                    organization_id=version.organization_id,
                    document_version_id=version.id,
                    field_name=c.field_name,
                    line_item_index=c.line_item_index,
                    raw_value=c.raw_value,
                    normalized_value=norm_val,
                    unit=norm_unit,
                    source_page=c.source_page,
                    bounding_box=c.bounding_box,
                    supporting_text=c.supporting_text,
                    extraction_method=c.extraction_method,
                    confidence=c.confidence,
                    confidence_type=c.confidence_type,
                    review_status="extracted",
                    evidence_verified=c.evidence_verified,
                )
            )

        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        version.extraction_status = (
            ProcessingStatus.NEEDS_REVIEW.value
            if cls_result.requires_review
            else ProcessingStatus.COMPLETED.value
        )
        version.extraction_method = "+".join(sorted(sources_used))
        version.extraction_error = None
        if document:
            document.processing_status = version.extraction_status

        job.status = "completed"
        job.completed_at = datetime.now(UTC)
        job.processing_ms = elapsed_ms
        job.error_message = None

        record_audit_event(
            db,
            action="document.extracted",
            entity_type="document_version",
            entity_id=version.id,
            organization_id=version.organization_id,
            document_version_id=version.id,
            after_state={
                "pages": len(pages),
                "fields_extracted": len(found_names),
                "predicted_type": cls_result.predicted_type,
                "processing_ms": elapsed_ms,
            },
        )
        db.commit()
        return job

    except DocumentExtractionError as exc:
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        version.extraction_status = ProcessingStatus.FAILED.value
        version.extraction_error = str(exc)
        if document:
            document.processing_status = ProcessingStatus.FAILED.value
        job.status = "failed"
        job.completed_at = datetime.now(UTC)
        job.processing_ms = elapsed_ms
        job.error_message = str(exc)
        db.commit()
        return job
    except Exception as exc:
        logger.exception("Unexpected error processing DocumentVersion %s", version_id)
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        version.extraction_status = ProcessingStatus.FAILED.value
        version.extraction_error = "Internal extraction error."
        if document:
            document.processing_status = ProcessingStatus.FAILED.value
        job.status = "failed"
        job.completed_at = datetime.now(UTC)
        job.processing_ms = elapsed_ms
        job.error_message = str(exc)[:500]
        db.commit()
        return job
