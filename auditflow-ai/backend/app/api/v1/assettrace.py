import csv
import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.assettrace.benchmarks import execute_full_benchmark_suite
from app.assettrace.custody import (
    ALLOWED_ASSET_TRANSITIONS,
    ALLOWED_CLAIM_TRANSITIONS,
    append_custody_event,
    verify_custody_chain,
)
from app.assettrace.dsa import (
    AssetHashMap,
    ClaimScheduleItem,
    CustodyGraph,
    DynamicClaimMinHeap,
    GraphEdge,
    GraphNode,
    InvertedIndexBM25,
    PrefixTrie,
    compute_dynamic_priority,
)
from app.assettrace.fingerprinting import (
    compute_asset_fingerprint,
    compute_image_features,
    generate_qr_svg,
)
from app.assettrace.matching import (
    MatchInputItem,
    evaluate_ownership_evidence,
    rank_candidates_amrs,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.models.assettrace import (
    AssetBenchmarkRun,
    AssetLocation,
    AssetLocationEdge,
    AssetNotification,
    AssetStatus,
    ClaimStatus,
    CustodyCheckpoint,
    CustodyEvent,
    FoundAsset,
    HandoverToken,
    LostReport,
    MatchCandidate,
    OwnershipClaim,
    OwnershipEvidence,
)
from app.models.auth import RoleName
from app.services.audit import record_audit_event
from app.services.storage import LocalStorageService, validate_upload_bytes

router = APIRouter(prefix="/assettrace", tags=["AssetTrace 2.0"])

STAFF_ROLES = {
    RoleName.ORG_ADMIN.value,
    RoleName.TRADE_OPERATOR.value,
    RoleName.COMPLIANCE_REVIEWER.value,
}


# --- Schemas ---
class LocationCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    location_type: str = "security_office"
    operating_hours: str = "08:00-20:00"
    capacity: int = Field(default=100, ge=1, le=10000)
    is_accessible: bool = True
    is_active: bool = True
    staff_available: bool = True
    x_coord: float = 0.0
    y_coord: float = 0.0


class LocationUpdate(BaseModel):
    is_accessible: bool | None = None
    is_active: bool | None = None
    staff_available: bool | None = None
    capacity: int | None = Field(default=None, ge=1, le=10000)
    operating_hours: str | None = None


class EdgeCreate(BaseModel):
    from_location_id: str
    to_location_id: str
    distance_meters: float = Field(gt=0.0, le=50000.0)
    estimated_minutes: float = Field(gt=0.0, le=600.0)
    is_accessible: bool = True
    is_open: bool = True
    staff_escort_required: bool = False


class EdgeUpdate(BaseModel):
    is_open: bool | None = None
    is_accessible: bool | None = None
    staff_escort_required: bool | None = None


class RouteRequest(BaseModel):
    from_location_id: str
    to_location_id: str
    require_accessible: bool = False


class FoundAssetCreate(BaseModel):
    asset_tag: str = Field(min_length=2, max_length=60)
    category: str = Field(min_length=2, max_length=80)
    brand: str | None = None
    model: str | None = None
    color: str | None = None
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(min_length=3, max_length=4000)
    found_location_id: str | None = None
    current_location_id: str | None = None
    condition: str = "good"
    criticality: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    serial_number: str | None = None
    public_attributes: dict[str, Any] = Field(default_factory=dict)
    protected_attributes: dict[str, Any] = Field(default_factory=dict)


class LostReportCreate(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    brand: str | None = None
    model: str | None = None
    color: str | None = None
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(min_length=3, max_length=4000)
    lost_date: datetime | None = None
    lost_time_uncertain: bool = False
    last_known_location_id: str | None = None
    distinguishing_features: str | None = None
    private_evidence_hint: str | None = None
    contact_preference: str = "in_app"


class EvidenceItemInput(BaseModel):
    evidence_type: str = Field(
        pattern="^(serial_number|proof_of_purchase|distinguishing_trait|prior_registration|supporting_doc)$"
    )
    summary: str = Field(min_length=2, max_length=1000)
    protected_payload: dict[str, Any] = Field(default_factory=dict)


class ClaimCreate(BaseModel):
    found_asset_id: str
    lost_report_id: str | None = None
    evidence: list[EvidenceItemInput] = Field(default_factory=list)


class ClaimReviewRequest(BaseModel):
    decision: str = Field(pattern="^(UNDER_REVIEW|EVIDENCE_REQUIRED|APPROVED|REJECTED|ESCALATED)$")
    reason: str = Field(min_length=3, max_length=2000)
    escalation_note: str | None = None


class HandoverTokenCreate(BaseModel):
    expires_in_minutes: int = Field(default=60, ge=5, le=1440)


class HandoverRedeemRequest(BaseModel):
    raw_token: str | None = None
    fallback_code: str | None = None
    asset_id: str | None = None


class AssetTransferRequest(BaseModel):
    to_location_id: str
    notes: str = "Custody location transfer"


# --- Helpers ---
def _notify_user(
    db: Session,
    *,
    org_id: str,
    user_id: str | None,
    trigger_type: str,
    title: str,
    message: str,
    dedup_key: str | None = None,
    link: str | None = None,
) -> None:
    if not user_id:
        return
    if dedup_key:
        exists = (
            db.query(AssetNotification)
            .filter(
                AssetNotification.organization_id == org_id,
                AssetNotification.user_id == user_id,
                AssetNotification.dedup_key == dedup_key,
            )
            .first()
        )
        if exists:
            return
    db.add(
        AssetNotification(
            organization_id=org_id,
            user_id=user_id,
            trigger_type=trigger_type,
            dedup_key=dedup_key,
            title=title,
            message=message,
            link=link,
        )
    )


def _build_org_graph(db: Session, org_id: str) -> CustodyGraph:
    g = CustodyGraph()
    locs = db.query(AssetLocation).filter(AssetLocation.organization_id == org_id).all()
    edges = db.query(AssetLocationEdge).filter(AssetLocationEdge.organization_id == org_id).all()
    for loc in locs:
        g.add_node(
            GraphNode(
                id=loc.id,
                code=loc.code,
                name=loc.name,
                is_active=loc.is_active,
                is_accessible=loc.is_accessible,
                staff_available=loc.staff_available,
                capacity=loc.capacity,
                current_load=loc.current_load,
            )
        )
    for e in edges:
        g.add_edge(
            GraphEdge(
                from_id=e.from_location_id,
                to_id=e.to_location_id,
                distance_meters=e.distance_meters,
                estimated_minutes=e.estimated_minutes,
                is_open=e.is_open,
                is_accessible=e.is_accessible,
                staff_escort_required=e.staff_escort_required,
            ),
            bidirectional=True,
        )
    return g


def _serialize_asset(asset: FoundAsset, include_protected: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": asset.id,
        "asset_tag": asset.asset_tag,
        "category": asset.category,
        "brand": asset.brand,
        "model": asset.model,
        "color": asset.color,
        "title": asset.title,
        "description": asset.description,
        "found_at": asset.found_at,
        "found_location_id": asset.found_location_id,
        "current_location_id": asset.current_location_id,
        "condition": asset.condition,
        "criticality": asset.criticality,
        "status": asset.status,
        "public_attributes": asset.public_attributes,
        "fingerprint_hash": asset.fingerprint_hash,
        "has_image": bool(asset.image_storage_key or asset.image_embedding),
        "created_at": asset.created_at,
    }
    if include_protected:
        data["protected_attributes"] = asset.protected_attributes
    return data


# --- Locations & Routing ---
@router.get("/locations")
def list_locations(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    locs = (
        db.query(AssetLocation)
        .filter(AssetLocation.organization_id == ctx.organization.id)
        .order_by(AssetLocation.code.asc())
        .all()
    )
    return [
        {
            "id": loc.id,
            "code": loc.code,
            "name": loc.name,
            "location_type": loc.location_type,
            "operating_hours": loc.operating_hours,
            "capacity": loc.capacity,
            "current_load": loc.current_load,
            "is_accessible": loc.is_accessible,
            "is_active": loc.is_active,
            "staff_available": loc.staff_available,
            "x_coord": loc.x_coord,
            "y_coord": loc.y_coord,
        }
        for loc in locs
    ]


@router.post("/locations", status_code=status.HTTP_201_CREATED)
def create_location(
    payload: LocationCreate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(AssetLocation)
        .filter(
            AssetLocation.organization_id == ctx.organization.id,
            AssetLocation.code == payload.code.strip().upper(),
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Location code already exists.")

    loc = AssetLocation(
        organization_id=ctx.organization.id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        location_type=payload.location_type,
        operating_hours=payload.operating_hours,
        capacity=payload.capacity,
        is_accessible=payload.is_accessible,
        is_active=payload.is_active,
        staff_available=payload.staff_available,
        x_coord=payload.x_coord,
        y_coord=payload.y_coord,
    )
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return {"id": loc.id, "code": loc.code, "name": loc.name}


@router.patch("/locations/{location_id}")
def update_location(
    location_id: str,
    payload: LocationUpdate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    loc = (
        db.query(AssetLocation)
        .filter(
            AssetLocation.id == location_id,
            AssetLocation.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(loc, k, v)
    db.commit()
    db.refresh(loc)
    return {
        "id": loc.id,
        "code": loc.code,
        "is_active": loc.is_active,
        "is_accessible": loc.is_accessible,
        "staff_available": loc.staff_available,
    }


@router.get("/edges")
def list_edges(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    edges = (
        db.query(AssetLocationEdge)
        .filter(AssetLocationEdge.organization_id == ctx.organization.id)
        .all()
    )
    return [
        {
            "id": e.id,
            "from_location_id": e.from_location_id,
            "to_location_id": e.to_location_id,
            "distance_meters": e.distance_meters,
            "estimated_minutes": e.estimated_minutes,
            "is_accessible": e.is_accessible,
            "is_open": e.is_open,
            "staff_escort_required": e.staff_escort_required,
        }
        for e in edges
    ]


@router.post("/edges", status_code=status.HTTP_201_CREATED)
def create_edge(
    payload: EdgeCreate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    edge = AssetLocationEdge(
        organization_id=ctx.organization.id,
        **payload.model_dump(),
    )
    db.add(edge)
    db.commit()
    db.refresh(edge)
    return {"id": edge.id}


@router.patch("/edges/{edge_id}")
def update_edge(
    edge_id: str,
    payload: EdgeUpdate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR)),
    db: Session = Depends(get_db),
):
    edge = (
        db.query(AssetLocationEdge)
        .filter(
            AssetLocationEdge.id == edge_id,
            AssetLocationEdge.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(edge, k, v)
    db.commit()
    return {"id": edge.id, "is_open": edge.is_open, "is_accessible": edge.is_accessible}


@router.post("/routes/calculate")
def calculate_custody_route(
    payload: RouteRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    g = _build_org_graph(db, ctx.organization.id)
    constrained = g.shortest_path(
        payload.from_location_id,
        payload.to_location_id,
        constraint_aware=True,
        require_accessible=payload.require_accessible,
    )
    distance_only = g.shortest_path(
        payload.from_location_id,
        payload.to_location_id,
        constraint_aware=False,
    )

    alt = None
    if constrained.feasible and len(constrained.path_ids) >= 2:
        banned = {(constrained.path_ids[0], constrained.path_ids[1])}
        alt_res = g.shortest_path(
            payload.from_location_id,
            payload.to_location_id,
            constraint_aware=True,
            require_accessible=payload.require_accessible,
            banned_edges=banned,
        )
        if alt_res.feasible:
            alt = {
                "path_names": alt_res.path_names,
                "total_distance_meters": alt_res.total_distance_meters,
                "total_estimated_minutes": alt_res.total_estimated_minutes,
            }

    return {
        "constraint_aware": {
            "feasible": constrained.feasible,
            "path_ids": constrained.path_ids,
            "path_names": constrained.path_names,
            "total_distance_meters": constrained.total_distance_meters,
            "total_estimated_minutes": constrained.total_estimated_minutes,
            "total_cost": constrained.total_cost,
            "excluded_reasons": constrained.excluded_reasons,
            "explanation": constrained.explanation,
        },
        "distance_only_baseline": {
            "feasible": distance_only.feasible,
            "path_names": distance_only.path_names,
            "total_distance_meters": distance_only.total_distance_meters,
            "total_estimated_minutes": distance_only.total_estimated_minutes,
        },
        "alternative_route": alt,
    }


# --- Found Assets & Lost Reports ---
@router.get("/found-assets")
def list_found_assets(
    q: str | None = None,
    prefix: str | None = None,
    category: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    query = db.query(FoundAsset).filter(
        FoundAsset.organization_id == ctx.organization.id,
        FoundAsset.is_archived.is_(False),
    )
    if category:
        query = query.filter(FoundAsset.category == category.lower())
    if status_filter:
        query = query.filter(FoundAsset.status == status_filter)
    assets = query.order_by(FoundAsset.created_at.desc()).all()

    include_protected = ctx.role in STAFF_ROLES

    # Use HashMap, Trie, and InvertedIndexBM25 for fast DSA lookup/search
    hm = AssetHashMap()
    trie = PrefixTrie()
    bm25 = InvertedIndexBM25()
    for a in assets:
        hm.put(a.asset_tag, a)
        trie.insert(a.asset_tag, {"id": a.id, "asset_tag": a.asset_tag, "title": a.title})
        trie.insert(a.title, {"id": a.id, "asset_tag": a.asset_tag, "title": a.title})
        if a.brand:
            trie.insert(a.brand, {"id": a.id, "asset_tag": a.asset_tag, "title": a.title})
        bm25.add_document(
            a.id, f"{a.category} {a.brand or ''} {a.model or ''} {a.color or ''} {a.title} {a.description}"
        )

    if prefix:
        hits = trie.search_prefix(prefix, limit=25)
        hit_ids = {h["id"] for h in hits}
        assets = [a for a in assets if a.id in hit_ids]
    elif q:
        exact = hm.get(q.strip())
        if exact:
            assets = [exact]
        else:
            scores = bm25.score_query(q)
            assets = sorted(
                [a for a in assets if a.id in scores],
                key=lambda a: scores[a.id],
                reverse=True,
            )

    return {
        "items": [_serialize_asset(a, include_protected=include_protected) for a in assets],
        "dsa_stats": {"hashmap": hm.stats(), "indexed_docs": bm25.num_docs},
    }


@router.post("/found-assets", status_code=status.HTTP_201_CREATED)
def register_found_asset(
    payload: FoundAssetCreate,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    dup = (
        db.query(FoundAsset)
        .filter(
            FoundAsset.organization_id == ctx.organization.id,
            FoundAsset.asset_tag == payload.asset_tag.strip().upper(),
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="Asset tag already registered.")

    protected = dict(payload.protected_attributes)
    if payload.serial_number:
        protected["serial_number"] = payload.serial_number.strip().upper()

    settings = get_settings()
    fp_hash = compute_asset_fingerprint(
        settings.SECRET_KEY,
        category=payload.category,
        brand=payload.brand,
        model=payload.model,
        color=payload.color,
        serial_number=payload.serial_number,
        perceptual_hash=None,
    )

    loc_id = payload.current_location_id or payload.found_location_id
    asset = FoundAsset(
        organization_id=ctx.organization.id,
        asset_tag=payload.asset_tag.strip().upper(),
        category=payload.category.strip().lower(),
        brand=payload.brand,
        model=payload.model,
        color=payload.color,
        title=payload.title.strip(),
        description=payload.description.strip(),
        found_location_id=payload.found_location_id,
        current_location_id=loc_id,
        registered_by_id=ctx.user.id,
        condition=payload.condition,
        criticality=payload.criticality,
        status=AssetStatus.IN_CUSTODY.value,
        public_attributes=payload.public_attributes,
        protected_attributes=protected,
        fingerprint_hash=fp_hash,
    )
    db.add(asset)
    db.flush()

    append_custody_event(
        db,
        organization_id=ctx.organization.id,
        asset_id=asset.id,
        event_type="ASSET_REGISTERED",
        actor_user_id=ctx.user.id,
        previous_status=AssetStatus.FOUND.value,
        new_status=AssetStatus.IN_CUSTODY.value,
        previous_location_id=payload.found_location_id,
        new_location_id=loc_id,
        notes=f"Registered found asset {asset.asset_tag}",
    )
    record_audit_event(
        db,
        action="assettrace.found_asset_registered",
        entity_type="found_asset",
        entity_id=asset.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"asset_tag": asset.asset_tag, "category": asset.category},
    )
    db.commit()
    db.refresh(asset)
    return _serialize_asset(asset, include_protected=True)


@router.post("/found-assets/{asset_id}/image")
async def upload_found_asset_image(
    asset_id: str,
    file: UploadFile = File(...),
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    asset = (
        db.query(FoundAsset)
        .filter(FoundAsset.id == asset_id, FoundAsset.organization_id == ctx.organization.id)
        .first()
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Found asset not found.")
    content = await file.read()
    mime, _ = validate_upload_bytes(content, file.content_type)
    if mime not in {"image/png", "image/jpeg", "image/tiff"}:
        raise HTTPException(status_code=415, detail="Only PNG, JPEG, or TIFF images are supported.")

    feats = compute_image_features(content)
    storage = LocalStorageService()
    ext = ".png" if mime == "image/png" else ".jpg"
    key = storage.save_bytes(ctx.organization.id, f"assettrace/found/{asset.id}", ext, content)

    asset.image_storage_key = key
    asset.perceptual_hash = feats.perceptual_hash
    asset.image_embedding = feats.embedding
    asset.fingerprint_hash = compute_asset_fingerprint(
        get_settings().SECRET_KEY,
        category=asset.category,
        brand=asset.brand,
        model=asset.model,
        color=asset.color,
        serial_number=asset.protected_attributes.get("serial_number"),
        perceptual_hash=feats.perceptual_hash,
    )
    db.commit()
    return {"id": asset.id, "perceptual_hash": feats.perceptual_hash, "embedding_dim": len(feats.embedding)}


@router.get("/lost-reports")
def list_lost_reports(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(LostReport).filter(LostReport.organization_id == ctx.organization.id)
    if ctx.role not in STAFF_ROLES and ctx.role != RoleName.AUDITOR.value:
        q = q.filter(LostReport.reporter_user_id == ctx.user.id)
    reports = q.order_by(LostReport.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "report_code": r.report_code,
            "category": r.category,
            "brand": r.brand,
            "model": r.model,
            "color": r.color,
            "title": r.title,
            "description": r.description,
            "lost_date": r.lost_date,
            "lost_time_uncertain": r.lost_time_uncertain,
            "last_known_location_id": r.last_known_location_id,
            "distinguishing_features": r.distinguishing_features,
            "status": r.status,
            "has_image": bool(r.image_storage_key or r.image_embedding),
            "created_at": r.created_at,
        }
        for r in reports
    ]


@router.post("/lost-reports", status_code=status.HTTP_201_CREATED)
def create_lost_report(
    payload: LostReportCreate,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    dup = (
        db.query(LostReport)
        .filter(
            LostReport.organization_id == ctx.organization.id,
            LostReport.reporter_user_id == ctx.user.id,
            LostReport.category == payload.category.strip().lower(),
            LostReport.title == payload.title.strip(),
            LostReport.status == "OPEN",
        )
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=409,
            detail="An active lost report with the same category and title already exists.",
        )

    code = f"LR-{datetime.now(UTC).strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"
    report = LostReport(
        organization_id=ctx.organization.id,
        reporter_user_id=ctx.user.id,
        report_code=code,
        category=payload.category.strip().lower(),
        brand=payload.brand,
        model=payload.model,
        color=payload.color,
        title=payload.title.strip(),
        description=payload.description.strip(),
        lost_date=payload.lost_date or datetime.now(UTC),
        lost_time_uncertain=payload.lost_time_uncertain,
        last_known_location_id=payload.last_known_location_id,
        distinguishing_features=payload.distinguishing_features,
        private_evidence_hint=payload.private_evidence_hint,
        contact_preference=payload.contact_preference,
        status="OPEN",
    )
    db.add(report)
    record_audit_event(
        db,
        action="assettrace.lost_report_created",
        entity_type="lost_report",
        entity_id=code,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"category": report.category, "title": report.title},
    )
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "report_code": report.report_code,
        "category": report.category,
        "title": report.title,
        "status": report.status,
    }


@router.post("/lost-reports/{report_id}/image")
async def upload_lost_report_image(
    report_id: str,
    file: UploadFile = File(...),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    report = (
        db.query(LostReport)
        .filter(LostReport.id == report_id, LostReport.organization_id == ctx.organization.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Lost report not found.")
    if report.reporter_user_id != ctx.user.id and ctx.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Not authorized to edit this report.")
    content = await file.read()
    mime, _ = validate_upload_bytes(content, file.content_type)
    if mime not in {"image/png", "image/jpeg", "image/tiff"}:
        raise HTTPException(status_code=415, detail="Only PNG, JPEG, or TIFF images are supported.")

    feats = compute_image_features(content)
    storage = LocalStorageService()
    ext = ".png" if mime == "image/png" else ".jpg"
    key = storage.save_bytes(ctx.organization.id, f"assettrace/lost/{report.id}", ext, content)
    report.image_storage_key = key
    report.perceptual_hash = feats.perceptual_hash
    report.image_embedding = feats.embedding
    db.commit()
    return {"id": report.id, "perceptual_hash": feats.perceptual_hash}


# --- Multimodal Matching ---
@router.post("/lost-reports/{report_id}/match")
def run_multimodal_matching(
    report_id: str,
    top_k: int = Query(10, ge=1, le=25),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    report = (
        db.query(LostReport)
        .filter(LostReport.id == report_id, LostReport.organization_id == ctx.organization.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Lost report not found.")

    found_rows = (
        db.query(FoundAsset)
        .filter(
            FoundAsset.organization_id == ctx.organization.id,
            FoundAsset.is_archived.is_(False),
            FoundAsset.status.in_(
                [AssetStatus.FOUND.value, AssetStatus.REGISTERED.value, AssetStatus.IN_CUSTODY.value]
            ),
        )
        .all()
    )
    if not found_rows:
        return {"report_id": report.id, "candidates": []}

    g = _build_org_graph(db, ctx.organization.id)
    dist_map: dict[tuple[str, str], float] = {}
    if report.last_known_location_id:
        for f in found_rows:
            loc_id = f.found_location_id or f.current_location_id
            if loc_id and (report.last_known_location_id, loc_id) not in dist_map:
                res = g.shortest_path(report.last_known_location_id, loc_id, constraint_aware=False)
                if res.feasible:
                    dist_map[(report.last_known_location_id, loc_id)] = res.total_distance_meters

    lost_item = MatchInputItem(
        id=report.id,
        category=report.category,
        brand=report.brand,
        model=report.model,
        color=report.color,
        title=report.title,
        description=report.description,
        location_id=report.last_known_location_id,
        timestamp=report.lost_date,
        time_uncertain=report.lost_time_uncertain,
        distinguishing_features=report.distinguishing_features,
        image_embedding=report.image_embedding,
        perceptual_hash=report.perceptual_hash,
    )
    found_items = [
        MatchInputItem(
            id=f.id,
            category=f.category,
            brand=f.brand,
            model=f.model,
            color=f.color,
            title=f.title,
            description=f.description,
            location_id=f.found_location_id or f.current_location_id,
            timestamp=f.found_at,
            image_embedding=f.image_embedding,
            perceptual_hash=f.perceptual_hash,
        )
        for f in found_rows
    ]
    found_by_id = {f.id: f for f in found_rows}

    ranked = rank_candidates_amrs(
        lost_item,
        found_items,
        adaptive=True,
        normalize_missing=True,
        distance_map=dist_map,
        top_k=top_k,
    )

    db.query(MatchCandidate).filter(MatchCandidate.lost_report_id == report.id).delete()
    include_protected = ctx.role in STAFF_ROLES
    out = []
    for r in ranked:
        db.add(
            MatchCandidate(
                organization_id=ctx.organization.id,
                lost_report_id=report.id,
                found_asset_id=r.found_asset_id,
                amrs_score=r.amrs_score,
                visual_score=r.visual_score,
                text_score=r.text_score,
                location_score=r.location_score,
                temporal_score=r.temporal_score,
                attribute_score=r.attribute_score,
                weights_used=r.weights_used,
                missing_modalities=r.missing_modalities,
                matching_attributes=r.matching_attributes,
                conflicting_attributes=r.conflicting_attributes,
                explanation=r.explanation,
                uncertainty_note=r.uncertainty_note,
            )
        )
        asset = found_by_id[r.found_asset_id]
        out.append(
            {
                "found_asset": _serialize_asset(asset, include_protected=include_protected),
                "amrs_score": r.amrs_score,
                "visual_score": r.visual_score,
                "text_score": r.text_score,
                "location_score": r.location_score,
                "temporal_score": r.temporal_score,
                "attribute_score": r.attribute_score,
                "weights_used": r.weights_used,
                "missing_modalities": r.missing_modalities,
                "matching_attributes": r.matching_attributes,
                "conflicting_attributes": r.conflicting_attributes,
                "explanation": r.explanation,
                "uncertainty_note": r.uncertainty_note,
            }
        )

    if ranked and ranked[0].amrs_score >= 0.55:
        _notify_user(
            db,
            org_id=ctx.organization.id,
            user_id=report.reporter_user_id,
            trigger_type="potential_match_found",
            dedup_key=f"match:{report.id}:{ranked[0].found_asset_id}",
            title="Potential Matching Item Identified",
            message=f"A candidate item matched lost report {report.report_code} (AMRS {ranked[0].amrs_score:.2f}). Submit ownership evidence for staff review.",
            link="/assettrace/matching",
        )
    db.commit()
    return {"report_id": report.id, "candidates": out}


@router.get("/lost-reports/{report_id}/matches")
def get_saved_matches(
    report_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(MatchCandidate, FoundAsset)
        .join(FoundAsset, FoundAsset.id == MatchCandidate.found_asset_id)
        .filter(
            MatchCandidate.lost_report_id == report_id,
            MatchCandidate.organization_id == ctx.organization.id,
        )
        .order_by(MatchCandidate.amrs_score.desc())
        .all()
    )
    include_protected = ctx.role in STAFF_ROLES
    return [
        {
            "found_asset": _serialize_asset(asset, include_protected=include_protected),
            "amrs_score": mc.amrs_score,
            "visual_score": mc.visual_score,
            "text_score": mc.text_score,
            "location_score": mc.location_score,
            "temporal_score": mc.temporal_score,
            "attribute_score": mc.attribute_score,
            "weights_used": mc.weights_used,
            "missing_modalities": mc.missing_modalities,
            "matching_attributes": mc.matching_attributes,
            "conflicting_attributes": mc.conflicting_attributes,
            "explanation": mc.explanation,
            "uncertainty_note": mc.uncertainty_note,
        }
        for mc, asset in rows
    ]


# --- Ownership Claims & Min-Heap Priority Queue ---
@router.get("/claims")
def list_claims(
    status_filter: str | None = Query(None, alias="status"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = (
        db.query(OwnershipClaim, FoundAsset)
        .join(FoundAsset, FoundAsset.id == OwnershipClaim.found_asset_id)
        .filter(OwnershipClaim.organization_id == ctx.organization.id)
    )
    if ctx.role not in STAFF_ROLES and ctx.role != RoleName.AUDITOR.value:
        q = q.filter(OwnershipClaim.claimant_user_id == ctx.user.id)
    if status_filter:
        q = q.filter(OwnershipClaim.status == status_filter)

    rows = q.all()
    now = datetime.now(UTC)
    heap = DynamicClaimMinHeap()
    row_map: dict[str, tuple[OwnershipClaim, FoundAsset]] = {}

    for idx, (clm, asset) in enumerate(rows):
        submitted = clm.submitted_at
        if submitted.tzinfo is None:
            submitted = submitted.replace(tzinfo=UTC)
        wait_hrs = max(0.0, (now - submitted).total_seconds() / 3600.0)
        readiness = clm.evidence_confidence_score / 100.0
        sched_item = ClaimScheduleItem(
            claim_id=clm.id,
            criticality=asset.criticality,
            waiting_hours=wait_hrs,
            evidence_readiness=readiness,
            submitted_seq=idx,
            needs_extra_review=(clm.status == ClaimStatus.ESCALATED.value),
        )
        dyn_score = heap.push_or_update(sched_item)
        clm.priority_score = dyn_score
        row_map[clm.id] = (clm, asset)

    ordered: list[dict[str, Any]] = []
    include_evidence_payload = ctx.role in STAFF_ROLES
    while True:
        popped = heap.pop_next()
        if not popped:
            break
        sched, dyn_score = popped
        clm, asset = row_map[sched.claim_id]
        tokens = (
            db.query(HandoverToken)
            .filter(HandoverToken.claim_id == clm.id)
            .order_by(HandoverToken.created_at.desc())
            .all()
        )
        ordered.append(
            {
                "id": clm.id,
                "found_asset_id": clm.found_asset_id,
                "asset_tag": asset.asset_tag,
                "asset_title": asset.title,
                "asset_criticality": asset.criticality,
                "asset_status": asset.status,
                "lost_report_id": clm.lost_report_id,
                "claimant_user_id": clm.claimant_user_id,
                "status": clm.status,
                "evidence_confidence_score": clm.evidence_confidence_score,
                "evidence_decision": clm.evidence_decision,
                "priority_score": dyn_score,
                "priority_tier": clm.priority_tier,
                "waiting_hours": round(sched.waiting_hours, 2),
                "review_reason": clm.review_reason,
                "escalation_note": clm.escalation_note,
                "submitted_at": clm.submitted_at,
                "evidence": [
                    {
                        "id": ev.id,
                        "evidence_type": ev.evidence_type,
                        "summary": ev.summary,
                        "verified_status": ev.verified_status,
                        **(
                            {"protected_payload": ev.protected_payload}
                            if include_evidence_payload or clm.claimant_user_id == ctx.user.id
                            else {}
                        ),
                    }
                    for ev in clm.evidence_items
                ],
                "latest_handover_token": (
                    {
                        "id": tokens[0].id,
                        "status": tokens[0].status,
                        "fallback_code": tokens[0].fallback_code,
                        "expires_at": tokens[0].expires_at,
                    }
                    if tokens
                    else None
                ),
            }
        )
    db.commit()
    return {"items": ordered}


@router.post("/claims", status_code=status.HTTP_201_CREATED)
def submit_ownership_claim(
    payload: ClaimCreate,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = (
        db.query(FoundAsset)
        .filter(
            FoundAsset.id == payload.found_asset_id,
            FoundAsset.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Found asset not found.")
    if asset.status in {AssetStatus.RETURNED.value, AssetStatus.CLOSED.value}:
        raise HTTPException(status_code=409, detail="Asset has already been returned or closed.")

    ev_dicts = [e.model_dump() for e in payload.evidence]
    ev_score, ev_decision = evaluate_ownership_evidence(ev_dicts, asset.protected_attributes)
    prio_score, prio_tier = compute_dynamic_priority(
        ClaimScheduleItem(
            claim_id="new",
            criticality=asset.criticality,
            waiting_hours=0.0,
            evidence_readiness=ev_score / 100.0,
        )
    )

    claim = OwnershipClaim(
        organization_id=ctx.organization.id,
        found_asset_id=asset.id,
        lost_report_id=payload.lost_report_id,
        claimant_user_id=ctx.user.id,
        status=ClaimStatus.SUBMITTED.value,
        evidence_confidence_score=ev_score,
        evidence_decision=ev_decision,
        priority_score=prio_score,
        priority_tier=prio_tier,
    )
    db.add(claim)
    db.flush()

    for ev in payload.evidence:
        canonical = json.dumps(ev.protected_payload, sort_keys=True).encode("utf-8")
        db.add(
            OwnershipEvidence(
                organization_id=ctx.organization.id,
                claim_id=claim.id,
                evidence_type=ev.evidence_type,
                summary=ev.summary,
                protected_payload=ev.protected_payload,
                sha256_hash=hashlib.sha256(canonical).hexdigest(),
                consistency_score=ev_score,
            )
        )

    append_custody_event(
        db,
        organization_id=ctx.organization.id,
        asset_id=asset.id,
        event_type="CLAIM_SUBMITTED",
        actor_user_id=ctx.user.id,
        previous_status=asset.status,
        new_status=asset.status,
        previous_location_id=asset.current_location_id,
        new_location_id=asset.current_location_id,
        notes=f"Claim {claim.id[:8]} submitted (evidence assessment: {ev_decision})",
    )
    _notify_user(
        db,
        org_id=ctx.organization.id,
        user_id=ctx.user.id,
        trigger_type="claim_submitted",
        dedup_key=f"claim_sub:{claim.id}",
        title="Ownership Claim Submitted",
        message=f"Your claim for {asset.asset_tag} has been queued (priority tier: {prio_tier}).",
        link="/assettrace/claims",
    )
    db.commit()
    db.refresh(claim)
    return {
        "id": claim.id,
        "status": claim.status,
        "evidence_confidence_score": claim.evidence_confidence_score,
        "evidence_decision": claim.evidence_decision,
        "priority_score": claim.priority_score,
        "priority_tier": claim.priority_tier,
    }


@router.post("/claims/{claim_id}/review")
def review_claim(
    claim_id: str,
    payload: ClaimReviewRequest,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER)),
    db: Session = Depends(get_db),
):
    claim = (
        db.query(OwnershipClaim)
        .filter(
            OwnershipClaim.id == claim_id,
            OwnershipClaim.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    allowed = ALLOWED_CLAIM_TRANSITIONS.get(claim.status, set())
    if payload.decision not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid claim transition from '{claim.status}' to '{payload.decision}'.",
        )

    asset = db.get(FoundAsset, claim.found_asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Associated asset not found.")

    if payload.decision == ClaimStatus.APPROVED.value:
        if asset.status == AssetStatus.RETURNED.value:
            raise HTTPException(status_code=409, detail="Asset has already been returned.")
        # Prevent approving two competing claims simultaneously
        other_approved = (
            db.query(OwnershipClaim)
            .filter(
                OwnershipClaim.found_asset_id == asset.id,
                OwnershipClaim.id != claim.id,
                OwnershipClaim.status == ClaimStatus.APPROVED.value,
            )
            .first()
        )
        if other_approved:
            raise HTTPException(
                status_code=409,
                detail="Another competing claim is already approved for this asset.",
            )

    prev_claim_status = claim.status
    claim.status = payload.decision
    claim.reviewed_by_id = ctx.user.id
    claim.review_reason = payload.reason
    if payload.escalation_note:
        claim.escalation_note = payload.escalation_note

    if payload.decision == ClaimStatus.APPROVED.value:
        prev_asset_status = asset.status
        asset.status = AssetStatus.RETURN_AUTHORIZED.value
        append_custody_event(
            db,
            organization_id=ctx.organization.id,
            asset_id=asset.id,
            event_type="HANDOVER_AUTHORIZED",
            actor_user_id=ctx.user.id,
            previous_status=prev_asset_status,
            new_status=asset.status,
            previous_location_id=asset.current_location_id,
            new_location_id=asset.current_location_id,
            notes=f"Claim {claim.id[:8]} approved: {payload.reason}",
        )
    else:
        append_custody_event(
            db,
            organization_id=ctx.organization.id,
            asset_id=asset.id,
            event_type=f"CLAIM_{payload.decision}",
            actor_user_id=ctx.user.id,
            previous_status=asset.status,
            new_status=asset.status,
            previous_location_id=asset.current_location_id,
            new_location_id=asset.current_location_id,
            notes=f"Claim {claim.id[:8]} {prev_claim_status}->{payload.decision}: {payload.reason}",
        )

    _notify_user(
        db,
        org_id=ctx.organization.id,
        user_id=claim.claimant_user_id,
        trigger_type=f"claim_{payload.decision.lower()}",
        title=f"Claim {payload.decision.replace('_', ' ').title()}",
        message=f"Claim status for {asset.asset_tag} updated: {payload.reason}",
        link="/assettrace/claims",
    )
    record_audit_event(
        db,
        action="assettrace.claim_reviewed",
        entity_type="ownership_claim",
        entity_id=claim.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        before_state={"status": prev_claim_status},
        after_state={"status": claim.status, "reason": payload.reason},
    )
    db.commit()
    return {"id": claim.id, "status": claim.status, "asset_status": asset.status}


# --- Secure QR Handover ---
@router.post("/claims/{claim_id}/handover-token")
def generate_handover_token(
    claim_id: str,
    payload: HandoverTokenCreate,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    claim = (
        db.query(OwnershipClaim)
        .filter(
            OwnershipClaim.id == claim_id,
            OwnershipClaim.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if claim.claimant_user_id != ctx.user.id and ctx.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Not authorized to generate handover token.")
    if claim.status != ClaimStatus.APPROVED.value:
        raise HTTPException(status_code=400, detail="Claim must be APPROVED before generating a handover token.")

    asset = db.get(FoundAsset, claim.found_asset_id)
    if not asset or asset.status != AssetStatus.RETURN_AUTHORIZED.value:
        raise HTTPException(status_code=409, detail="Asset is not in RETURN_AUTHORIZED status.")

    # Revoke any prior active tokens for this claim
    prior_active = (
        db.query(HandoverToken)
        .filter(HandoverToken.claim_id == claim.id, HandoverToken.status == "ACTIVE")
        .all()
    )
    now = datetime.now(UTC)
    for t in prior_active:
        t.status = "REVOKED"
        t.revoked_at = now

    raw_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    fallback_code = f"AT-{secrets.token_hex(3).upper()}"
    expires_at = now + timedelta(minutes=payload.expires_in_minutes)

    tok = HandoverToken(
        organization_id=ctx.organization.id,
        claim_id=claim.id,
        asset_id=asset.id,
        token_hash=token_hash,
        fallback_code=fallback_code,
        expires_at=expires_at,
        status="ACTIVE",
    )
    db.add(tok)
    db.commit()
    db.refresh(tok)

    # QR payload contains ONLY opaque token reference (no personal/evidence data)
    qr_svg = generate_qr_svg(f"ASSETTRACE:{raw_token}")
    return {
        "token_id": tok.id,
        "raw_token": raw_token,
        "fallback_code": fallback_code,
        "expires_at": tok.expires_at,
        "qr_svg": qr_svg,
    }


@router.post("/handover/redeem")
def redeem_handover_token(
    payload: HandoverRedeemRequest,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    if not payload.raw_token and not payload.fallback_code:
        raise HTTPException(status_code=400, detail="Provide either raw_token or fallback_code.")

    q = db.query(HandoverToken).filter(HandoverToken.organization_id == ctx.organization.id)
    if payload.raw_token:
        clean_tok = payload.raw_token.replace("ASSETTRACE:", "").strip()
        tok_hash = hashlib.sha256(clean_tok.encode("utf-8")).hexdigest()
        tok = q.filter(HandoverToken.token_hash == tok_hash).first()
    else:
        tok = (
            q.filter(HandoverToken.fallback_code == (payload.fallback_code or "").strip().upper())
            .order_by(HandoverToken.created_at.desc())
            .first()
        )

    if not tok:
        raise HTTPException(status_code=404, detail="Handover token not found.")
    if payload.asset_id and tok.asset_id != payload.asset_id:
        raise HTTPException(status_code=400, detail="Token does not belong to the specified asset.")
    if tok.status == "REDEEMED":
        raise HTTPException(status_code=409, detail="Handover token has already been redeemed.")
    if tok.status == "REVOKED":
        raise HTTPException(status_code=409, detail="Handover token has been revoked.")

    now = datetime.now(UTC)
    exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=UTC)
    if now > exp:
        tok.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=410, detail="Handover token has expired.")

    asset = db.get(FoundAsset, tok.asset_id)
    claim = db.get(OwnershipClaim, tok.claim_id)
    if not asset or not claim or claim.status != ClaimStatus.APPROVED.value:
        raise HTTPException(status_code=409, detail="Asset or claim is no longer eligible for handover.")
    if asset.status != AssetStatus.RETURN_AUTHORIZED.value:
        raise HTTPException(status_code=409, detail=f"Asset status '{asset.status}' cannot be redeemed.")

    # Atomic status update check
    updated = (
        db.query(HandoverToken)
        .filter(HandoverToken.id == tok.id, HandoverToken.status == "ACTIVE")
        .update({"status": "REDEEMED", "redeemed_at": now, "redeemed_by_staff_id": ctx.user.id})
    )
    if updated == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="Token was concurrently redeemed.")

    prev_status = asset.status
    asset.status = AssetStatus.RETURNED.value
    if claim.lost_report_id:
        lr = db.get(LostReport, claim.lost_report_id)
        if lr:
            lr.status = "RECOVERED"

    append_custody_event(
        db,
        organization_id=ctx.organization.id,
        asset_id=asset.id,
        event_type="ASSET_RETURNED",
        actor_user_id=ctx.user.id,
        previous_status=prev_status,
        new_status=AssetStatus.RETURNED.value,
        previous_location_id=asset.current_location_id,
        new_location_id=asset.current_location_id,
        notes=f"Secure handover completed via token {tok.id[:8]}",
    )
    _notify_user(
        db,
        org_id=ctx.organization.id,
        user_id=claim.claimant_user_id,
        trigger_type="asset_returned",
        title="Asset Handover Completed",
        message=f"Asset {asset.asset_tag} has been securely returned.",
        link="/assettrace",
    )
    db.commit()
    return {
        "status": "REDEEMED",
        "asset_id": asset.id,
        "asset_tag": asset.asset_tag,
        "asset_status": asset.status,
    }


# --- Custody Ledger & Transfers ---
@router.get("/assets/{asset_id}/custody")
def get_asset_custody_ledger(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = (
        db.query(FoundAsset)
        .filter(FoundAsset.id == asset_id, FoundAsset.organization_id == ctx.organization.id)
        .first()
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found.")

    events = (
        db.query(CustodyEvent)
        .filter(CustodyEvent.asset_id == asset.id)
        .order_by(CustodyEvent.sequence_num.asc())
        .all()
    )
    checkpoint = (
        db.query(CustodyCheckpoint)
        .filter(CustodyCheckpoint.asset_id == asset.id)
        .order_by(CustodyCheckpoint.last_sequence_num.desc())
        .first()
    )
    integrity = verify_custody_chain(events, checkpoint)

    return {
        "asset_id": asset.id,
        "asset_tag": asset.asset_tag,
        "status": asset.status,
        "integrity": integrity,
        "events": [
            {
                "id": e.id,
                "sequence_num": e.sequence_num,
                "event_type": e.event_type,
                "actor_user_id": e.actor_user_id,
                "previous_status": e.previous_status,
                "new_status": e.new_status,
                "previous_location_id": e.previous_location_id,
                "new_location_id": e.new_location_id,
                "notes": e.notes,
                "event_timestamp": e.event_timestamp,
                "prev_event_hash": e.prev_event_hash,
                "event_hash": e.event_hash,
            }
            for e in events
        ],
    }


@router.post("/assets/{asset_id}/transfer")
def transfer_asset_location(
    asset_id: str,
    payload: AssetTransferRequest,
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.TRADE_OPERATOR, RoleName.COMPLIANCE_REVIEWER)
    ),
    db: Session = Depends(get_db),
):
    asset = (
        db.query(FoundAsset)
        .filter(FoundAsset.id == asset_id, FoundAsset.organization_id == ctx.organization.id)
        .first()
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if AssetStatus.IN_CUSTODY.value not in ALLOWED_ASSET_TRANSITIONS.get(asset.status, set()):
        raise HTTPException(status_code=400, detail=f"Cannot transfer asset in status '{asset.status}'.")

    dest = (
        db.query(AssetLocation)
        .filter(
            AssetLocation.id == payload.to_location_id,
            AssetLocation.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not dest or not dest.is_active:
        raise HTTPException(status_code=400, detail="Destination location is invalid or inactive.")
    if dest.current_load >= dest.capacity:
        raise HTTPException(status_code=409, detail="Destination storage location is at full capacity.")

    prev_loc = asset.current_location_id
    asset.current_location_id = dest.id
    dest.current_load += 1
    if prev_loc:
        old_loc = db.get(AssetLocation, prev_loc)
        if old_loc and old_loc.current_load > 0:
            old_loc.current_load -= 1

    ev = append_custody_event(
        db,
        organization_id=ctx.organization.id,
        asset_id=asset.id,
        event_type="LOCATION_TRANSFER",
        actor_user_id=ctx.user.id,
        previous_status=asset.status,
        new_status=asset.status,
        previous_location_id=prev_loc,
        new_location_id=dest.id,
        notes=payload.notes,
    )
    db.commit()
    return {"asset_id": asset.id, "new_location_id": dest.id, "event_hash": ev.event_hash}


# --- Notifications, Loss Prevention Analytics & Research ---
@router.get("/notifications")
def list_notifications(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AssetNotification)
        .filter(
            AssetNotification.organization_id == ctx.organization.id,
            AssetNotification.user_id == ctx.user.id,
        )
        .order_by(AssetNotification.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": n.id,
            "trigger_type": n.trigger_type,
            "title": n.title,
            "message": n.message,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    n = (
        db.query(AssetNotification)
        .filter(
            AssetNotification.id == notif_id,
            AssetNotification.user_id == ctx.user.id,
            AssetNotification.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.get("/analytics/summary")
def loss_prevention_analytics(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    org_id = ctx.organization.id
    total_found = db.query(FoundAsset).filter(FoundAsset.organization_id == org_id).count()
    returned_count = (
        db.query(FoundAsset)
        .filter(
            FoundAsset.organization_id == org_id,
            FoundAsset.status.in_([AssetStatus.RETURNED.value, AssetStatus.CLOSED.value]),
        )
        .count()
    )
    unclaimed_inventory = (
        db.query(FoundAsset)
        .filter(
            FoundAsset.organization_id == org_id,
            FoundAsset.status.in_([AssetStatus.FOUND.value, AssetStatus.REGISTERED.value, AssetStatus.IN_CUSTODY.value]),
        )
        .count()
    )
    total_lost = db.query(LostReport).filter(LostReport.organization_id == org_id).count()
    pending_claims = (
        db.query(OwnershipClaim)
        .filter(
            OwnershipClaim.organization_id == org_id,
            OwnershipClaim.status.in_(
                [
                    ClaimStatus.SUBMITTED.value,
                    ClaimStatus.UNDER_REVIEW.value,
                    ClaimStatus.EVIDENCE_REQUIRED.value,
                    ClaimStatus.ESCALATED.value,
                ]
            ),
        )
        .count()
    )
    custody_transfers = (
        db.query(CustodyEvent)
        .filter(CustodyEvent.organization_id == org_id, CustodyEvent.event_type == "LOCATION_TRANSFER")
        .count()
    )

    cat_rows = (
        db.query(LostReport.category, func.count(LostReport.id))
        .filter(LostReport.organization_id == org_id)
        .group_by(LostReport.category)
        .all()
    )
    loc_rows = (
        db.query(AssetLocation.name, func.count(LostReport.id))
        .join(LostReport, LostReport.last_known_location_id == AssetLocation.id)
        .filter(LostReport.organization_id == org_id)
        .group_by(AssetLocation.name)
        .all()
    )

    recovery_rate = round((returned_count / total_found) * 100.0, 1) if total_found else 0.0
    # Simple historical-frequency baseline forecast (privacy-preserving aggregate only)
    baseline_forecast = round(total_lost * 1.0, 1)

    return {
        "metrics": {
            "total_found_assets": total_found,
            "total_lost_reports": total_lost,
            "returned_assets": returned_count,
            "recovery_rate_pct": recovery_rate,
            "unclaimed_inventory": unclaimed_inventory,
            "pending_verification_workload": pending_claims,
            "custody_transfers": custody_transfers,
            "historical_frequency_baseline_forecast": baseline_forecast,
        },
        "lost_by_category": [{"category": c, "count": cnt} for c, cnt in cat_rows],
        "loss_hotspots": [{"location": name, "count": cnt} for name, cnt in loc_rows],
    }


@router.post("/research/run")
def run_assettrace_benchmarks(
    seed: int = Query(42, ge=1, le=99999),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    results = execute_full_benchmark_suite(seed=seed)
    run = AssetBenchmarkRun(
        organization_id=ctx.organization.id,
        suite_name="AssetTrace 2.0 Comprehensive Benchmark & Ablation",
        dataset_size=80,
        random_seed=seed,
        results_payload=results,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"id": run.id, "seed": run.random_seed, "results": run.results_payload, "created_at": run.created_at}


@router.get("/research/runs")
def list_assettrace_benchmarks(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(AssetBenchmarkRun)
        .filter(AssetBenchmarkRun.organization_id == ctx.organization.id)
        .order_by(AssetBenchmarkRun.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "suite_name": r.suite_name,
            "dataset_size": r.dataset_size,
            "random_seed": r.random_seed,
            "results": r.results_payload,
            "created_at": r.created_at,
        }
        for r in runs
    ]


@router.get("/research/runs/{run_id}/export")
def export_benchmark_run(
    run_id: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    run = (
        db.query(AssetBenchmarkRun)
        .filter(
            AssetBenchmarkRun.id == run_id,
            AssetBenchmarkRun.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Benchmark run not found.")

    if format == "json":
        return Response(
            content=json.dumps(run.results_payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="assettrace-bench-{run.id[:8]}.json"'},
        )

    sio = StringIO()
    w = csv.writer(sio)
    w.writerow(["method", "precision_at_1", "recall_at_5", "mrr", "total_latency_ms", "avg_query_ms"])
    for method, vals in run.results_payload.get("matching_and_ablation", {}).items():
        w.writerow([
            method,
            vals.get("precision_at_1"),
            vals.get("recall_at_5"),
            vals.get("mrr"),
            vals.get("total_latency_ms"),
            vals.get("avg_query_ms"),
        ])
    return Response(
        content=sio.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="assettrace-bench-{run.id[:8]}.csv"'},
    )
