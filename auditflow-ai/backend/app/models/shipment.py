from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDTimestampMixin


class ShipmentStatus(str, Enum):
    DRAFT = "draft"
    DOCUMENTS_UPLOADED = "documents_uploaded"
    PROCESSING = "processing"
    PENDING_REVIEW = "pending_review"
    NEEDS_CORRECTION = "needs_correction"
    VERIFIED_PASSED = "verified_passed"
    VERIFIED_FAILED = "verified_failed"
    APPROVED_INTERNAL = "approved_internal"
    REJECTED_INTERNAL = "rejected_internal"
    ARCHIVED = "archived"


class Shipment(Base, UUIDTimestampMixin):
    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference_number", name="uq_org_shipment_ref"),
        Index("ix_shipments_org_status", "organization_id", "status"),
        Index("ix_shipments_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference_number: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(
        String(20), nullable=False, default="import"
    )  # import / export
    exporter_name: Mapped[str] = mapped_column(String(255), nullable=False)
    importer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    origin_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    destination_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    shipment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    transport_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="sea")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    product_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    container_numbers: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default=ShipmentStatus.DRAFT.value, index=True
    )
    assigned_reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    parties: Mapped[list["ShipmentParty"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )
    items: Mapped[list["ShipmentItem"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )


class ShipmentParty(Base, UUIDTimestampMixin):
    __tablename__ = "shipment_parties"

    shipment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # exporter, importer, consignor, consignee
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="parties")


class ShipmentItem(Base, UUIDTimestampMixin):
    __tablename__ = "shipment_items"

    shipment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(default=1, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hs_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    origin_country: Mapped[str | None] = mapped_column(String(100), nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="items")
