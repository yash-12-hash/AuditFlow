import re
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.auth import Organization, OrganizationMembership, RoleName, User, UserSession
from app.models.system import OrganizationSetting
from app.models.verification import VerificationProfile
from app.schemas.auth import (
    LoginRequest,
    OrganizationSummary,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.schemas.common import MessageResponse
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or f"org-{uuid.uuid4().hex[:6]}"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    base_slug = _slugify(payload.organization_name)
    slug = base_slug
    if db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

    org = Organization(
        name=payload.organization_name.strip(),
        slug=slug,
        country_code=payload.country_code.upper(),
        ai_processing_authorized=False,
    )
    db.add(org)
    db.flush()

    user = User(
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=user.id,
        role=RoleName.ORG_ADMIN.value,
        is_active=True,
    )
    db.add(membership)

    org_settings = OrganizationSetting(
        organization_id=org.id,
        ai_provider="none",
        ai_authorized=False,
    )
    db.add(org_settings)

    default_profile = VerificationProfile(
        organization_id=org.id,
        name="Standard India Import/Export Pre-Filing",
        description="Default pre-filing cross-document consistency profile.",
        jurisdiction=payload.country_code.upper(),
        required_documents=[
            "commercial_invoice",
            "packing_list",
            "bill_of_lading",
            "certificate_of_origin",
        ],
        is_default=True,
    )
    db.add(default_profile)

    settings = get_settings()
    session_id = str(uuid.uuid4())
    refresh_jti = str(uuid.uuid4())
    session = UserSession(
        id=session_id,
        user_id=user.id,
        organization_id=org.id,
        refresh_jti=refresh_jti,
        user_agent=request.headers.get("user-agent", "")[:300],
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)

    record_audit_event(
        db,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        organization_id=org.id,
        user_id=user.id,
        after_state={"email": user.email, "org_slug": org.slug, "role": RoleName.ORG_ADMIN.value},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    access = create_access_token(
        subject=user.id, org_id=org.id, role=RoleName.ORG_ADMIN.value, session_id=session.id
    )
    refresh = create_refresh_token(subject=user.id, org_id=org.id, session_id=session.id)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )

    query = (
        db.query(OrganizationMembership)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .filter(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if payload.organization_slug:
        query = query.filter(Organization.slug == payload.organization_slug)

    membership = query.first()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active organization membership found for this user.",
        )

    settings = get_settings()
    session_id = str(uuid.uuid4())
    session = UserSession(
        id=session_id,
        user_id=user.id,
        organization_id=membership.organization_id,
        refresh_jti=str(uuid.uuid4()),
        user_agent=request.headers.get("user-agent", "")[:300],
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    user.last_login_at = datetime.now(UTC)
    db.add(session)

    record_audit_event(
        db,
        action="auth.login",
        entity_type="user_session",
        entity_id=session.id,
        organization_id=membership.organization_id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    access = create_access_token(
        subject=user.id,
        org_id=membership.organization_id,
        role=membership.role,
        session_id=session.id,
    )
    refresh = create_refresh_token(
        subject=user.id,
        org_id=membership.organization_id,
        session_id=session.id,
    )
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

    session = db.get(UserSession, decoded.get("sid"))
    if not session or session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked.")

    membership = (
        db.query(OrganizationMembership)
        .filter(
            OrganizationMembership.user_id == session.user_id,
            OrganizationMembership.organization_id == session.organization_id,
            OrganizationMembership.is_active.is_(True),
        )
        .first()
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Membership inactive.")

    settings = get_settings()
    session.last_seen_at = datetime.now(UTC)
    db.commit()

    access = create_access_token(
        subject=session.user_id,
        org_id=session.organization_id,
        role=membership.role,
        session_id=session.id,
    )
    new_refresh = create_refresh_token(
        subject=session.user_id,
        org_id=session.organization_id,
        session_id=session.id,
    )
    return TokenResponse(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    session = db.get(UserSession, ctx.session_id)
    if session and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="auth.logout",
        entity_type="user_session",
        entity_id=ctx.session_id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
    )
    db.commit()
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserProfileResponse)
def get_me(ctx: CurrentContext = Depends(get_current_context)):
    return UserProfileResponse(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        is_active=ctx.user.is_active,
        is_email_verified=ctx.user.is_email_verified,
        role=ctx.role,
        organization=OrganizationSummary(
            id=ctx.organization.id,
            name=ctx.organization.name,
            slug=ctx.organization.slug,
            country_code=ctx.organization.country_code,
            is_demo=ctx.organization.is_demo,
            ai_processing_authorized=ctx.organization.ai_processing_authorized,
        ),
        last_login_at=ctx.user.last_login_at,
    )
