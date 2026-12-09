from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDTimestampMixin


class AuditEvent(Base, UUIDTimestampMixin):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_org_created", "organization_id", "created_at"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
    )

    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    document_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    before_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Notification(Base, UUIDTimestampMixin):
    __tablename__ = "notifications"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class GeneratedReport(Base, UUIDTimestampMixin):
    __tablename__ = "generated_reports"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shipment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verification_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("verification_runs.id", ondelete="SET NULL"), nullable=True
    )
    generated_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    format: Mapped[str] = mapped_column(String(20), nullable=False)  # pdf, csv, json
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class OrganizationSetting(Base, UUIDTimestampMixin):
    __tablename__ = "organization_settings"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    default_profile_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ai_provider: Mapped[str] = mapped_column(String(40), default="none", nullable=False)
    ai_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quantity_tolerance_pct: Mapped[float] = mapped_column(default=0.0, nullable=False)
    weight_tolerance_pct: Mapped[float] = mapped_column(default=2.0, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)


class ResearchExperiment(Base, UUIDTimestampMixin):
    __tablename__ = "research_experiments"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="completed", nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    results_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
