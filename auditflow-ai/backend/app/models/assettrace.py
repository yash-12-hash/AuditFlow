from datetime import datetime
from enum import Enum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDTimestampMixin, utcnow


class AssetStatus(str, Enum):
    FOUND = "FOUND"
    REGISTERED = "REGISTERED"
    IN_CUSTODY = "IN_CUSTODY"
    RETURN_AUTHORIZED = "RETURN_AUTHORIZED"
    RETURNED = "RETURNED"
    CLOSED = "CLOSED"


class ClaimStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    EVIDENCE_REQUIRED = "EVIDENCE_REQUIRED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"


class CriticalityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AssetLocation(Base, UUIDTimestampMixin):
    __tablename__ = "asset_locations"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_asset_loc_org_code"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    location_type: Mapped[str] = mapped_column(String(60), default="security_office", nullable=False)
    operating_hours: Mapped[str] = mapped_column(String(80), default="08:00-20:00", nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    current_load: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_accessible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    staff_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    x_coord: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    y_coord: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class AssetLocationEdge(Base, UUIDTimestampMixin):
    __tablename__ = "asset_location_edges"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_location_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("asset_locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_location_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("asset_locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    distance_meters: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    estimated_minutes: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    is_accessible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    staff_escort_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FoundAsset(Base, UUIDTimestampMixin):
    __tablename__ = "found_assets"
    __table_args__ = (
        UniqueConstraint("organization_id", "asset_tag", name="uq_found_asset_org_tag"),
        Index("ix_found_assets_org_status", "organization_id", "status"),
        Index("ix_found_assets_org_cat", "organization_id", "category"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_tag: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    color: Mapped[str | None] = mapped_column(String(60), nullable=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    found_location_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("asset_locations.id", ondelete="SET NULL"), nullable=True
    )
    current_location_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("asset_locations.id", ondelete="SET NULL"), nullable=True
    )
    registered_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    condition: Mapped[str] = mapped_column(String(60), default="good", nullable=False)
    criticality: Mapped[str] = mapped_column(
        String(30), default=CriticalityLevel.MEDIUM.value, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(40), default=AssetStatus.IN_CUSTODY.value, nullable=False, index=True
    )
    public_attributes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    protected_attributes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    fingerprint_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    image_embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    image_storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LostReport(Base, UUIDTimestampMixin):
    __tablename__ = "lost_reports"
    __table_args__ = (
        UniqueConstraint("organization_id", "report_code", name="uq_lost_report_org_code"),
        Index("ix_lost_reports_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reporter_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    report_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    color: Mapped[str | None] = mapped_column(String(60), nullable=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    lost_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    lost_time_uncertain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_known_location_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("asset_locations.id", ondelete="SET NULL"), nullable=True
    )
    distinguishing_features: Mapped[str | None] = mapped_column(Text, nullable=True)
    private_evidence_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_preference: Mapped[str] = mapped_column(String(60), default="in_app", nullable=False)
    image_storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    image_embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="OPEN", nullable=False, index=True)


class MatchCandidate(Base, UUIDTimestampMixin):
    __tablename__ = "match_candidates"
    __table_args__ = (
        UniqueConstraint("lost_report_id", "found_asset_id", name="uq_match_lost_found"),
        Index("ix_match_org_score", "organization_id", "amrs_score"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lost_report_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lost_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    found_asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("found_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amrs_score: Mapped[float] = mapped_column(Float, nullable=False)
    visual_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    temporal_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    attribute_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    weights_used: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_modalities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    matching_attributes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    conflicting_attributes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_note: Mapped[str] = mapped_column(Text, nullable=False)


class OwnershipClaim(Base, UUIDTimestampMixin):
    __tablename__ = "ownership_claims"
    __table_args__ = (
        Index("ix_claims_org_status", "organization_id", "status"),
        Index("ix_claims_org_priority", "organization_id", "priority_score"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    found_asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("found_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lost_report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("lost_reports.id", ondelete="SET NULL"), nullable=True
    )
    claimant_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(40), default=ClaimStatus.SUBMITTED.value, nullable=False, index=True
    )
    evidence_confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_decision: Mapped[str] = mapped_column(
        String(60), default="insufficient_evidence", nullable=False
    )
    priority_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    priority_tier: Mapped[str] = mapped_column(String(30), default="normal", nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    reviewed_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_officer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    evidence_items: Mapped[list["OwnershipEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class OwnershipEvidence(Base, UUIDTimestampMixin):
    __tablename__ = "ownership_evidence"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ownership_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(60), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    protected_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    consistency_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    verified_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)

    claim: Mapped["OwnershipClaim"] = relationship(back_populates="evidence_items")


class CustodyEvent(Base, UUIDTimestampMixin):
    __tablename__ = "custody_events"
    __table_args__ = (
        UniqueConstraint("asset_id", "sequence_num", name="uq_custody_asset_seq"),
        Index("ix_custody_org_asset", "organization_id", "asset_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("found_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_num: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    previous_location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
    prev_event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class CustodyCheckpoint(Base, UUIDTimestampMixin):
    __tablename__ = "custody_checkpoints"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("found_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    last_sequence_num: Mapped[int] = mapped_column(Integer, nullable=False)
    last_event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    checkpoint_signature: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_ok: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class HandoverToken(Base, UUIDTimestampMixin):
    __tablename__ = "handover_tokens"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ownership_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("found_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    fallback_code: Mapped[str] = mapped_column(String(24), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    redeemed_by_staff_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)


class AssetNotification(Base, UUIDTimestampMixin):
    __tablename__ = "asset_notifications"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trigger_type: Mapped[str] = mapped_column(String(60), nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AssetBenchmarkRun(Base, UUIDTimestampMixin):
    __tablename__ = "asset_benchmark_runs"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    suite_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dataset_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, default=42, nullable=False)
    results_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
