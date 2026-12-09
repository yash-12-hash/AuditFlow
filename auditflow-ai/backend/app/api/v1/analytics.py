from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.models.auth import RoleName
from app.models.document import Document, DocumentVersion, ExtractionJob
from app.models.shipment import Shipment, ShipmentStatus
from app.models.system import AuditEvent
from app.models.verification import Finding, FindingStatus, VerificationRun

router = APIRouter(tags=["Analytics & System"])


@router.get("/dashboard/summary")
def dashboard_summary(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    org_id = ctx.organization.id
    total_shipments = (
        db.query(Shipment)
        .filter(Shipment.organization_id == org_id, Shipment.is_archived.is_(False))
        .count()
    )
    awaiting_processing = (
        db.query(Shipment)
        .filter(
            Shipment.organization_id == org_id,
            Shipment.status.in_(
                [
                    ShipmentStatus.DRAFT.value,
                    ShipmentStatus.DOCUMENTS_UPLOADED.value,
                    ShipmentStatus.PROCESSING.value,
                ]
            ),
        )
        .count()
    )
    requiring_review = (
        db.query(Shipment)
        .filter(
            Shipment.organization_id == org_id,
            Shipment.status.in_(
                [
                    ShipmentStatus.PENDING_REVIEW.value,
                    ShipmentStatus.VERIFIED_FAILED.value,
                    ShipmentStatus.NEEDS_CORRECTION.value,
                ]
            ),
        )
        .count()
    )
    completed_runs = (
        db.query(VerificationRun).filter(VerificationRun.organization_id == org_id).count()
    )
    open_discrepancies = (
        db.query(Finding)
        .filter(
            Finding.organization_id == org_id,
            Finding.status.in_(
                [
                    FindingStatus.OPEN.value,
                    FindingStatus.IN_REVIEW.value,
                    FindingStatus.REOPENED.value,
                ]
            ),
        )
        .count()
    )
    high_priority_findings = (
        db.query(Finding)
        .filter(
            Finding.organization_id == org_id,
            Finding.status.in_([FindingStatus.OPEN.value, FindingStatus.IN_REVIEW.value]),
            Finding.severity.in_(["critical", "high"]),
        )
        .count()
    )
    documents_processed = db.query(Document).filter(Document.organization_id == org_id).count()
    corrected_documents = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.organization_id == org_id, DocumentVersion.version_number > 1)
        .count()
    )

    status_rows = (
        db.query(Shipment.status, func.count(Shipment.id))
        .filter(Shipment.organization_id == org_id, Shipment.is_archived.is_(False))
        .group_by(Shipment.status)
        .all()
    )
    cat_rows = (
        db.query(Finding.category, func.count(Finding.id))
        .filter(Finding.organization_id == org_id)
        .group_by(Finding.category)
        .all()
    )

    recent_shipments = (
        db.query(Shipment)
        .filter(Shipment.organization_id == org_id, Shipment.is_archived.is_(False))
        .order_by(Shipment.created_at.desc())
        .limit(8)
        .all()
    )
    recent_activities = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == org_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(10)
        .all()
    )
    jobs = (
        db.query(ExtractionJob.status, func.count(ExtractionJob.id))
        .filter(ExtractionJob.organization_id == org_id)
        .group_by(ExtractionJob.status)
        .all()
    )

    return {
        "metrics": {
            "total_shipments": total_shipments,
            "awaiting_processing": awaiting_processing,
            "completed_verification_runs": completed_runs,
            "requiring_review": requiring_review,
            "open_discrepancies": open_discrepancies,
            "high_priority_findings": high_priority_findings,
            "documents_processed": documents_processed,
            "recently_corrected_documents": corrected_documents,
        },
        "shipment_status_distribution": [{"status": s, "count": c} for s, c in status_rows],
        "discrepancies_by_category": [{"category": cat, "count": c} for cat, c in cat_rows],
        "processing_jobs_status": {st: cnt for st, cnt in jobs},
        "recent_shipments": [
            {
                "id": sh.id,
                "reference_number": sh.reference_number,
                "direction": sh.direction,
                "exporter_name": sh.exporter_name,
                "importer_name": sh.importer_name,
                "status": sh.status,
                "created_at": sh.created_at,
            }
            for sh in recent_shipments
        ],
        "recent_activities": [
            {
                "id": ev.id,
                "action": ev.action,
                "entity_type": ev.entity_type,
                "entity_id": ev.entity_id,
                "created_at": ev.created_at,
            }
            for ev in recent_activities
        ],
    }


@router.get("/audit-logs")
def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    action: str | None = None,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.AUDITOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    q = db.query(AuditEvent).filter(AuditEvent.organization_id == ctx.organization.id)
    if action:
        q = q.filter(AuditEvent.action.ilike(f"%{action}%"))
    total = q.count()
    items = (
        q.order_by(AuditEvent.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": e.id,
                "user_id": e.user_id,
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "correlation_id": e.correlation_id,
                "before_state": e.before_state,
                "after_state": e.after_state,
                "created_at": e.created_at,
            }
            for e in items
        ],
    }


@router.get("/system/status")
def system_status(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    recent_jobs = (
        db.query(ExtractionJob)
        .filter(ExtractionJob.organization_id == ctx.organization.id)
        .order_by(ExtractionJob.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "ai_provider": settings.AI_PROVIDER,
        "ai_degraded": settings.AI_PROVIDER == "none",
        "redis_configured": bool(settings.REDIS_URL),
        "recent_jobs": [
            {
                "id": j.id,
                "document_version_id": j.document_version_id,
                "status": j.status,
                "attempts": j.attempts,
                "processing_ms": j.processing_ms,
                "error_message": j.error_message,
                "created_at": j.created_at,
            }
            for j in recent_jobs
        ],
    }
