from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.models.auth import RoleName
from app.models.shipment import Shipment, ShipmentItem, ShipmentParty, ShipmentStatus
from app.models.verification import VerificationRun
from app.schemas.common import PaginatedResponse
from app.schemas.shipment import ShipmentCreate, ShipmentResponse, ShipmentUpdate
from app.services.audit import record_audit_event
from app.services.verification_service import run_shipment_verification

router = APIRouter(prefix="/shipments", tags=["Shipments"])


@router.get("", response_model=PaginatedResponse[ShipmentResponse])
def list_shipments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    direction: str | None = None,
    include_archived: bool = False,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(Shipment).filter(Shipment.organization_id == ctx.organization.id)
    if not include_archived:
        q = q.filter(Shipment.is_archived.is_(False))
    if status_filter:
        q = q.filter(Shipment.status == status_filter)
    if direction:
        q = q.filter(Shipment.direction == direction)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Shipment.reference_number.ilike(like),
                Shipment.exporter_name.ilike(like),
                Shipment.importer_name.ilike(like),
                Shipment.product_summary.ilike(like),
            )
        )

    total = q.count()
    sort_col = getattr(Shipment, sort_by, Shipment.created_at)
    order_fn = desc if sort_order.lower() == "desc" else asc
    items = q.order_by(order_fn(sort_col)).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=ShipmentResponse, status_code=status.HTTP_201_CREATED)
def create_shipment(
    payload: ShipmentCreate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Shipment)
        .filter(
            Shipment.organization_id == ctx.organization.id,
            Shipment.reference_number == payload.reference_number.strip(),
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A shipment with this reference number already exists in your organization.",
        )

    shipment = Shipment(
        organization_id=ctx.organization.id,
        reference_number=payload.reference_number.strip(),
        direction=payload.direction,
        exporter_name=payload.exporter_name.strip(),
        importer_name=payload.importer_name.strip(),
        origin_country=payload.origin_country,
        destination_country=payload.destination_country,
        shipment_date=payload.shipment_date,
        transport_mode=payload.transport_mode,
        currency=payload.currency.upper(),
        product_summary=payload.product_summary,
        container_numbers=payload.container_numbers,
        notes=payload.notes,
        created_by_id=ctx.user.id,
        status=ShipmentStatus.DRAFT.value,
    )
    db.add(shipment)
    db.flush()

    for item in payload.items:
        db.add(
            ShipmentItem(
                shipment_id=shipment.id,
                organization_id=ctx.organization.id,
                line_number=item.line_number,
                description=item.description,
                hs_code=item.hs_code,
                quantity=item.quantity,
                unit=item.unit,
                unit_price=item.unit_price,
                total_price=item.total_price,
                origin_country=item.origin_country,
            )
        )
    for party in payload.parties:
        db.add(
            ShipmentParty(
                shipment_id=shipment.id,
                organization_id=ctx.organization.id,
                role=party.role,
                name=party.name,
                address=party.address,
                country_code=party.country_code,
                tax_id=party.tax_id,
            )
        )

    record_audit_event(
        db,
        action="shipment.created",
        entity_type="shipment",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"reference_number": shipment.reference_number},
    )
    db.commit()
    db.refresh(shipment)
    return shipment


@router.get("/{shipment_id}", response_model=ShipmentResponse)
def get_shipment(
    shipment_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    return shipment


@router.patch("/{shipment_id}", response_model=ShipmentResponse)
def update_shipment(
    shipment_id: str,
    payload: ShipmentUpdate,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(shipment, k, v)

    record_audit_event(
        db,
        action="shipment.updated",
        entity_type="shipment",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state=updates,
    )
    db.commit()
    db.refresh(shipment)
    return shipment


@router.post("/{shipment_id}/archive", response_model=ShipmentResponse)
def archive_shipment(
    shipment_id: str,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    shipment.is_archived = True
    shipment.archived_at = datetime.now(UTC)
    shipment.status = ShipmentStatus.ARCHIVED.value
    record_audit_event(
        db,
        action="shipment.archived",
        entity_type="shipment",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
    )
    db.commit()
    db.refresh(shipment)
    return shipment


@router.post("/{shipment_id}/verify")
def verify_shipment(
    shipment_id: str,
    profile_id: str | None = None,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    vrun = run_shipment_verification(
        db, shipment=shipment, user_id=ctx.user.id, profile_id=profile_id
    )
    return {
        "verification_run_id": vrun.id,
        "run_number": vrun.run_number,
        "overall_result": vrun.overall_result,
        "internal_review_score": vrun.internal_review_score,
        "score_formula_version": vrun.score_formula_version,
        "score_explanation": vrun.score_explanation,
        "completed_at": vrun.completed_at,
    }


@router.get("/{shipment_id}/verification-runs")
def list_verification_runs(
    shipment_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.id == shipment_id,
            Shipment.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    runs = (
        db.query(VerificationRun)
        .filter(
            VerificationRun.shipment_id == shipment.id,
            VerificationRun.organization_id == ctx.organization.id,
        )
        .order_by(VerificationRun.run_number.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "run_number": r.run_number,
            "status": r.status,
            "overall_result": r.overall_result,
            "internal_review_score": r.internal_review_score,
            "score_formula_version": r.score_formula_version,
            "score_explanation": r.score_explanation,
            "document_snapshot": r.document_snapshot,
            "completed_at": r.completed_at,
            "created_at": r.created_at,
            "rule_results": [
                {
                    "rule_code": rr.rule_code,
                    "rule_name": rr.rule_name,
                    "rule_version": rr.rule_version,
                    "status": rr.status,
                    "severity": rr.severity,
                    "explanation": rr.explanation,
                    "details": rr.details,
                }
                for rr in r.rule_results
            ],
        }
        for r in runs
    ]
