from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.models.auth import RoleName
from app.models.document import (
    Document,
    DocumentPage,
    DocumentType,
    DocumentVersion,
    ExtractedField,
    ExtractionJob,
    ProcessingStatus,
)
from app.models.shipment import Shipment, ShipmentStatus
from app.models.verification import CorrectionRequest
from app.normalization.normalizer import normalize_field_value
from app.schemas.document import (
    DocumentClassifyOverride,
    DocumentResponse,
    ExtractedFieldResponse,
    ExtractedFieldUpdate,
)
from app.services.audit import record_audit_event
from app.services.storage import LocalStorageService, validate_upload_bytes
from app.services.verification_service import run_shipment_verification
from app.workers.worker import enqueue_extraction_job

router = APIRouter(tags=["Documents"])


def _get_org_shipment(db: Session, org_id: str, shipment_id: str) -> Shipment:
    shipment = (
        db.query(Shipment)
        .filter(Shipment.id == shipment_id, Shipment.organization_id == org_id)
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    return shipment


@router.get("/shipments/{shipment_id}/documents", response_model=list[DocumentResponse])
def list_shipment_documents(
    shipment_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    _get_org_shipment(db, ctx.organization.id, shipment_id)
    docs = (
        db.query(Document)
        .filter(
            Document.shipment_id == shipment_id,
            Document.organization_id == ctx.organization.id,
        )
        .order_by(Document.created_at.asc())
        .all()
    )
    return docs


@router.post(
    "/shipments/{shipment_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    shipment_id: str,
    file: UploadFile = File(...),
    document_type: str = Form(DocumentType.UNKNOWN.value),
    sync_process: bool = Query(True),
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    shipment = _get_org_shipment(db, ctx.organization.id, shipment_id)
    content = await file.read()
    verified_mime, sha256_hex = validate_upload_bytes(content, file.content_type)

    # Duplicate detection within same shipment
    dup = (
        db.query(DocumentVersion)
        .join(Document, Document.id == DocumentVersion.document_id)
        .filter(
            Document.shipment_id == shipment.id,
            DocumentVersion.organization_id == ctx.organization.id,
            DocumentVersion.sha256_hash == sha256_hex,
        )
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate file detected (SHA-256 matches '{dup.original_filename}').",
        )

    ext = Path(file.filename or "document.pdf").suffix or ".pdf"
    storage = LocalStorageService()
    storage_key = storage.save_bytes(ctx.organization.id, shipment.id, ext, content)

    valid_types = {t.value for t in DocumentType}
    doc_type = document_type if document_type in valid_types else DocumentType.UNKNOWN.value
    manual_override = doc_type != DocumentType.UNKNOWN.value

    doc = Document(
        organization_id=ctx.organization.id,
        shipment_id=shipment.id,
        document_type=doc_type,
        manual_override=manual_override,
        current_version_number=1,
        processing_status=ProcessingStatus.QUEUED.value,
    )
    db.add(doc)
    db.flush()

    ver = DocumentVersion(
        organization_id=ctx.organization.id,
        document_id=doc.id,
        version_number=1,
        original_filename=(file.filename or "uploaded_document")[:300],
        mime_type=verified_mime,
        file_size_bytes=len(content),
        sha256_hash=sha256_hex,
        storage_key=storage_key,
        uploaded_by_id=ctx.user.id,
        extraction_status=ProcessingStatus.QUEUED.value,
        is_current=True,
    )
    db.add(ver)
    db.flush()

    db.add(
        ExtractionJob(
            organization_id=ctx.organization.id,
            document_version_id=ver.id,
            status="queued",
        )
    )
    if shipment.status == ShipmentStatus.DRAFT.value:
        shipment.status = ShipmentStatus.DOCUMENTS_UPLOADED.value

    record_audit_event(
        db,
        action="document.uploaded",
        entity_type="document",
        entity_id=doc.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        document_version_id=ver.id,
        after_state={"filename": ver.original_filename, "sha256": sha256_hex, "type": doc_type},
    )
    db.commit()

    enqueue_extraction_job(ver.id, synchronous=sync_process)
    db.refresh(doc)
    return doc


@router.post("/documents/{document_id}/versions", response_model=DocumentResponse)
async def upload_corrected_version(
    document_id: str,
    file: UploadFile = File(...),
    correction_note: str = Form("Corrected document uploaded"),
    reverify: bool = Query(True),
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.organization_id == ctx.organization.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    content = await file.read()
    verified_mime, sha256_hex = validate_upload_bytes(content, file.content_type)

    # Preserve all prior versions: mark prior current=False without deleting
    prior_versions = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).all()
    for pv in prior_versions:
        pv.is_current = False

    new_ver_num = doc.current_version_number + 1
    doc.current_version_number = new_ver_num
    doc.processing_status = ProcessingStatus.QUEUED.value

    ext = Path(file.filename or "corrected.pdf").suffix or ".pdf"
    storage = LocalStorageService()
    storage_key = storage.save_bytes(ctx.organization.id, doc.shipment_id, ext, content)

    ver = DocumentVersion(
        organization_id=ctx.organization.id,
        document_id=doc.id,
        version_number=new_ver_num,
        original_filename=(file.filename or "corrected_document")[:300],
        mime_type=verified_mime,
        file_size_bytes=len(content),
        sha256_hash=sha256_hex,
        storage_key=storage_key,
        uploaded_by_id=ctx.user.id,
        extraction_status=ProcessingStatus.QUEUED.value,
        is_current=True,
        correction_note=correction_note,
    )
    db.add(ver)
    db.flush()

    db.add(
        ExtractionJob(
            organization_id=ctx.organization.id,
            document_version_id=ver.id,
            status="queued",
        )
    )

    # Update any open correction requests for this document
    open_reqs = (
        db.query(CorrectionRequest)
        .filter(
            CorrectionRequest.document_id == doc.id,
            CorrectionRequest.organization_id == ctx.organization.id,
            CorrectionRequest.status == "open",
        )
        .all()
    )
    for req in open_reqs:
        req.status = "submitted"
        req.submitted_version_id = ver.id

    record_audit_event(
        db,
        action="document.version_uploaded",
        entity_type="document_version",
        entity_id=ver.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        document_version_id=ver.id,
        after_state={"version_number": new_ver_num, "correction_note": correction_note},
    )
    db.commit()

    enqueue_extraction_job(ver.id, synchronous=True)

    if reverify:
        shipment = db.get(Shipment, doc.shipment_id)
        if shipment:
            run_shipment_verification(db, shipment=shipment, user_id=ctx.user.id)

    db.refresh(doc)
    return doc


@router.patch("/documents/{document_id}/classify", response_model=DocumentResponse)
def override_document_classification(
    document_id: str,
    payload: DocumentClassifyOverride,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.organization_id == ctx.organization.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    valid_types = {t.value for t in DocumentType}
    if payload.document_type not in valid_types:
        raise HTTPException(status_code=400, detail="Unsupported document type.")
    before = {"document_type": doc.document_type}
    doc.document_type = payload.document_type
    doc.manual_override = True
    record_audit_event(
        db,
        action="document.classification_overridden",
        entity_type="document",
        entity_id=doc.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        before_state=before,
        after_state={"document_type": doc.document_type},
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/document-versions/{version_id}/pages")
def get_document_pages(
    version_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ver = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Document version not found.")
    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_version_id == ver.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    return [
        {
            "page_number": p.page_number,
            "width": p.width,
            "height": p.height,
            "raw_text": p.raw_text,
            "extraction_source": p.extraction_source,
            "ocr_quality_score": p.ocr_quality_score,
        }
        for p in pages
    ]


@router.get("/document-versions/{version_id}/fields", response_model=list[ExtractedFieldResponse])
def get_extracted_fields(
    version_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ver = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Document version not found.")
    return (
        db.query(ExtractedField)
        .filter(ExtractedField.document_version_id == ver.id)
        .order_by(ExtractedField.field_name.asc())
        .all()
    )


@router.patch("/extracted-fields/{field_id}", response_model=ExtractedFieldResponse)
def update_extracted_field(
    field_id: str,
    payload: ExtractedFieldUpdate,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER, RoleName.TRADE_OPERATOR)
    ),
    db: Session = Depends(get_db),
):
    field = (
        db.query(ExtractedField)
        .filter(
            ExtractedField.id == field_id,
            ExtractedField.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not field:
        raise HTTPException(status_code=404, detail="Extracted field not found.")

    before = {
        "raw_value": field.raw_value,
        "normalized_value": field.normalized_value,
        "review_status": field.review_status,
    }
    if payload.raw_value is not None:
        field.raw_value = payload.raw_value
        norm_val, norm_u = normalize_field_value(
            field.field_name, payload.raw_value, payload.unit or field.unit
        )
        field.normalized_value = payload.normalized_value or norm_val
        field.unit = norm_u
    elif payload.normalized_value is not None:
        field.normalized_value = payload.normalized_value
    if payload.unit is not None:
        field.unit = payload.unit

    field.review_status = payload.review_status
    field.corrected_by_id = ctx.user.id

    record_audit_event(
        db,
        action="extracted_field.updated",
        entity_type="extracted_field",
        entity_id=field.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        document_version_id=field.document_version_id,
        before_state=before,
        after_state={
            "raw_value": field.raw_value,
            "normalized_value": field.normalized_value,
            "review_status": field.review_status,
        },
    )
    db.commit()
    db.refresh(field)
    return field


@router.get("/document-versions/{version_id}/download")
def download_document_version(
    version_id: str,
    inline: bool = Query(False),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ver = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Document version not found.")

    storage = LocalStorageService()
    path = storage.get_path(ver.storage_key)
    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(path),
        media_type=ver.mime_type,
        filename=ver.original_filename,
        headers={"Content-Disposition": f'{disposition}; filename="{ver.original_filename}"'},
    )
