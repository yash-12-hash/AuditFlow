from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.models.auth import RoleName
from app.models.shipment import Shipment, ShipmentStatus
from app.models.verification import (
    CorrectionRequest,
    Finding,
    ReviewDecision,
    VerificationProfile,
)
from app.rules.catalogue import RULE_CATALOGUE
from app.services.audit import record_audit_event

router = APIRouter(tags=["Findings & Review"])


class FindingReviewPayload(BaseModel):
    decision: str = Field(pattern="^(resolved|reopened|accepted_risk|in_review)$")
    reason: str = Field(min_length=2, max_length=2000)
    notes: str | None = None


class ShipmentDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(approved_internal|rejected_internal|needs_correction)$")
    reason: str = Field(min_length=2, max_length=2000)
    notes: str | None = None


class CorrectionRequestCreate(BaseModel):
    shipment_id: str
    document_id: str | None = None
    finding_id: str | None = None
    instructions: str = Field(min_length=3, max_length=2000)


@router.get("/findings")
def list_findings(
    shipment_id: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    severity: str | None = None,
    rule_code: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(Finding).filter(Finding.organization_id == ctx.organization.id)
    if shipment_id:
        q = q.filter(Finding.shipment_id == shipment_id)
    if status_filter:
        q = q.filter(Finding.status == status_filter)
    if severity:
        q = q.filter(Finding.severity == severity)
    if rule_code:
        q = q.filter(Finding.rule_code == rule_code)

    total = q.count()
    items = (
        q.order_by(Finding.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": f.id,
                "shipment_id": f.shipment_id,
                "verification_run_id": f.verification_run_id,
                "rule_code": f.rule_code,
                "rule_version": f.rule_version,
                "category": f.category,
                "severity": f.severity,
                "status": f.status,
                "title": f.title,
                "expected_value": f.expected_value,
                "observed_value": f.observed_value,
                "absolute_difference": f.absolute_difference,
                "relative_difference": f.relative_difference,
                "explanation": f.explanation,
                "suggested_action": f.suggested_action,
                "created_at": f.created_at,
                "evidence": [
                    {
                        "id": ev.id,
                        "document_id": ev.document_id,
                        "document_version_id": ev.document_version_id,
                        "document_type": ev.document_type,
                        "field_name": ev.field_name,
                        "page_number": ev.page_number,
                        "bounding_box": ev.bounding_box,
                        "supporting_text": ev.supporting_text,
                        "raw_value": ev.raw_value,
                        "normalized_value": ev.normalized_value,
                    }
                    for ev in f.evidence
                ],
            }
            for f in items
        ],
    }


@router.post("/findings/{finding_id}/review")
def review_finding(
    finding_id: str,
    payload: FindingReviewPayload,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER)),
    db: Session = Depends(get_db),
):
    finding = (
        db.query(Finding)
        .filter(Finding.id == finding_id, Finding.organization_id == ctx.organization.id)
        .first()
    )
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")

    before = {"status": finding.status}
    finding.status = payload.decision

    decision = ReviewDecision(
        organization_id=ctx.organization.id,
        shipment_id=finding.shipment_id,
        finding_id=finding.id,
        reviewer_id=ctx.user.id,
        decision=payload.decision,
        reason=payload.reason,
        notes=payload.notes,
    )
    db.add(decision)
    record_audit_event(
        db,
        action="finding.reviewed",
        entity_type="finding",
        entity_id=finding.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        before_state=before,
        after_state={"status": finding.status, "reason": payload.reason},
    )
    db.commit()
    return {"id": finding.id, "status": finding.status, "decision_id": decision.id}


@router.post("/shipments/{shipment_id}/review-decision")
def submit_shipment_review_decision(
    shipment_id: str,
    payload: ShipmentDecisionPayload,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER)),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(Shipment.id == shipment_id, Shipment.organization_id == ctx.organization.id)
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found.")

    before = {"status": shipment.status}
    shipment.status = payload.decision
    decision = ReviewDecision(
        organization_id=ctx.organization.id,
        shipment_id=shipment.id,
        reviewer_id=ctx.user.id,
        decision=payload.decision,
        reason=payload.reason,
        notes=payload.notes,
    )
    db.add(decision)
    record_audit_event(
        db,
        action="shipment.review_decision",
        entity_type="shipment",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        before_state=before,
        after_state={"status": shipment.status, "reason": payload.reason},
    )
    db.commit()
    return {
        "shipment_id": shipment.id,
        "status": shipment.status,
        "disclaimer": "Internal pre-filing review decision only; does not represent official customs clearance.",
    }


@router.get("/correction-requests")
def list_correction_requests(
    shipment_id: str | None = None,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(CorrectionRequest).filter(CorrectionRequest.organization_id == ctx.organization.id)
    if shipment_id:
        q = q.filter(CorrectionRequest.shipment_id == shipment_id)
    reqs = q.order_by(CorrectionRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "shipment_id": r.shipment_id,
            "document_id": r.document_id,
            "finding_id": r.finding_id,
            "status": r.status,
            "instructions": r.instructions,
            "submitted_version_id": r.submitted_version_id,
            "created_at": r.created_at,
        }
        for r in reqs
    ]


@router.post("/correction-requests", status_code=status.HTTP_201_CREATED)
def create_correction_request(
    payload: CorrectionRequestCreate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER)),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == payload.shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found.")

    req = CorrectionRequest(
        organization_id=ctx.organization.id,
        shipment_id=shipment.id,
        document_id=payload.document_id,
        finding_id=payload.finding_id,
        requested_by_id=ctx.user.id,
        instructions=payload.instructions,
        status="open",
    )
    shipment.status = ShipmentStatus.NEEDS_CORRECTION.value
    db.add(req)
    record_audit_event(
        db,
        action="correction.requested",
        entity_type="correction_request",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"instructions": payload.instructions},
    )
    db.commit()
    db.refresh(req)
    return {"id": req.id, "status": req.status, "shipment_id": req.shipment_id}


@router.get("/rules")
def list_rules(ctx: CurrentContext = Depends(get_current_context)):
    return [
        {
            "code": r.code,
            "name": r.name,
            "category": r.category,
            "description": r.description,
            "version": r.version,
            "rule_kind": r.rule_kind,
            "required_fields": r.required_fields,
            "comparison_method": r.comparison_method,
            "default_tolerance": r.default_tolerance,
            "severity": r.severity,
            "rationale": r.rationale,
        }
        for r in RULE_CATALOGUE
    ]


@router.get("/verification-profiles")
def list_profiles(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    profiles = (
        db.query(VerificationProfile)
        .filter(VerificationProfile.organization_id == ctx.organization.id)
        .all()
    )
    return [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "jurisdiction": p.jurisdiction,
            "required_documents": p.required_documents,
            "is_default": p.is_default,
        }
        for p in profiles
    ]
