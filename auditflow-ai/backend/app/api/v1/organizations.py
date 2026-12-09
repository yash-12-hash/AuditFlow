from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.core.security import hash_password
from app.models.auth import OrganizationMembership, RoleName, User
from app.models.system import OrganizationSetting
from app.schemas.auth import (
    MemberCreateRequest,
    MemberResponse,
    MemberRoleUpdateRequest,
    OrganizationSettingsResponse,
    OrganizationSettingsUpdate,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/organization", tags=["Organization & Users"])


@router.get("/members", response_model=list[MemberResponse])
def list_members(
    ctx: CurrentContext = Depends(
        require_roles(RoleName.ORG_ADMIN, RoleName.COMPLIANCE_REVIEWER, RoleName.AUDITOR)
    ),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .filter(OrganizationMembership.organization_id == ctx.organization.id)
        .order_by(OrganizationMembership.created_at.asc())
        .all()
    )
    return [
        MemberResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            is_active=membership.is_active and user.is_active,
            created_at=membership.created_at,
        )
        for membership, user in rows
    ]


@router.post("/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def add_member(
    payload: MemberCreateRequest,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN)),
    db: Session = Depends(get_db),
):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

    existing = (
        db.query(OrganizationMembership)
        .filter(
            OrganizationMembership.organization_id == ctx.organization.id,
            OrganizationMembership.user_id == user.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization.",
        )

    membership = OrganizationMembership(
        organization_id=ctx.organization.id,
        user_id=user.id,
        role=payload.role.value,
        is_active=True,
    )
    db.add(membership)
    record_audit_event(
        db,
        action="organization.member_added",
        entity_type="organization_membership",
        entity_id=user.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"email": user.email, "role": payload.role.value},
    )
    db.commit()
    db.refresh(membership)
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.patch("/members/{user_id}", response_model=MemberResponse)
def update_member_role(
    user_id: str,
    payload: MemberRoleUpdateRequest,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN)),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(OrganizationMembership)
        .filter(
            OrganizationMembership.organization_id == ctx.organization.id,
            OrganizationMembership.user_id == user_id,
        )
        .first()
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    before = {"role": membership.role, "is_active": membership.is_active}
    membership.role = payload.role.value
    membership.is_active = payload.is_active
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    record_audit_event(
        db,
        action="organization.member_updated",
        entity_type="organization_membership",
        entity_id=user_id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        before_state=before,
        after_state={"role": membership.role, "is_active": membership.is_active},
    )
    db.commit()
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.get("/settings", response_model=OrganizationSettingsResponse)
def get_org_settings(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    org_setting = (
        db.query(OrganizationSetting)
        .filter(OrganizationSetting.organization_id == ctx.organization.id)
        .first()
    )
    if not org_setting:
        org_setting = OrganizationSetting(organization_id=ctx.organization.id)
        db.add(org_setting)
        db.commit()
        db.refresh(org_setting)

    return OrganizationSettingsResponse(
        organization_id=ctx.organization.id,
        ai_processing_authorized=ctx.organization.ai_processing_authorized,
        ai_provider=org_setting.ai_provider,
        quantity_tolerance_pct=org_setting.quantity_tolerance_pct,
        weight_tolerance_pct=org_setting.weight_tolerance_pct,
        retention_days=org_setting.retention_days,
    )


@router.patch("/settings", response_model=OrganizationSettingsResponse)
def update_org_settings(
    payload: OrganizationSettingsUpdate,
    ctx: CurrentContext = Depends(require_roles(RoleName.ORG_ADMIN)),
    db: Session = Depends(get_db),
):
    org_setting = (
        db.query(OrganizationSetting)
        .filter(OrganizationSetting.organization_id == ctx.organization.id)
        .first()
    )
    if not org_setting:
        org_setting = OrganizationSetting(organization_id=ctx.organization.id)
        db.add(org_setting)

    if payload.ai_processing_authorized is not None:
        ctx.organization.ai_processing_authorized = payload.ai_processing_authorized
        org_setting.ai_authorized = payload.ai_processing_authorized
    if payload.ai_provider is not None:
        if payload.ai_provider not in {"none", "gemini", "ollama"}:
            raise HTTPException(status_code=400, detail="Unsupported AI provider.")
        org_setting.ai_provider = payload.ai_provider
    if payload.quantity_tolerance_pct is not None:
        org_setting.quantity_tolerance_pct = payload.quantity_tolerance_pct
    if payload.weight_tolerance_pct is not None:
        org_setting.weight_tolerance_pct = payload.weight_tolerance_pct
    if payload.retention_days is not None:
        org_setting.retention_days = payload.retention_days

    record_audit_event(
        db,
        action="organization.settings_updated",
        entity_type="organization_setting",
        entity_id=ctx.organization.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state=payload.model_dump(exclude_none=True),
    )
    db.commit()
    return OrganizationSettingsResponse(
        organization_id=ctx.organization.id,
        ai_processing_authorized=ctx.organization.ai_processing_authorized,
        ai_provider=org_setting.ai_provider,
        quantity_tolerance_pct=org_setting.quantity_tolerance_pct,
        weight_tolerance_pct=org_setting.weight_tolerance_pct,
        retention_days=org_setting.retention_days,
    )
