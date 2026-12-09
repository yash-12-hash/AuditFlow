from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ShipmentItemCreate(BaseModel):
    line_number: int = 1
    description: str = Field(min_length=1, max_length=2000)
    hs_code: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    origin_country: str | None = None


class ShipmentPartyCreate(BaseModel):
    role: str
    name: str
    address: str | None = None
    country_code: str | None = None
    tax_id: str | None = None


class ShipmentCreate(BaseModel):
    reference_number: str = Field(min_length=2, max_length=100)
    direction: str = Field(default="import", pattern="^(import|export)$")
    exporter_name: str = Field(min_length=1, max_length=255)
    importer_name: str = Field(min_length=1, max_length=255)
    origin_country: str | None = None
    destination_country: str | None = None
    shipment_date: date | None = None
    transport_mode: str = Field(default="sea", pattern="^(sea|air|road|rail|multimodal)$")
    currency: str = Field(default="USD", min_length=3, max_length=10)
    product_summary: str | None = None
    container_numbers: str | None = None
    notes: str | None = None
    items: list[ShipmentItemCreate] = Field(default_factory=list)
    parties: list[ShipmentPartyCreate] = Field(default_factory=list)


class ShipmentUpdate(BaseModel):
    exporter_name: str | None = None
    importer_name: str | None = None
    origin_country: str | None = None
    destination_country: str | None = None
    shipment_date: date | None = None
    transport_mode: str | None = None
    currency: str | None = None
    product_summary: str | None = None
    container_numbers: str | None = None
    notes: str | None = None
    assigned_reviewer_id: str | None = None


class ShipmentResponse(BaseModel):
    id: str
    organization_id: str
    reference_number: str
    direction: str
    exporter_name: str
    importer_name: str
    origin_country: str | None
    destination_country: str | None
    shipment_date: date | None
    transport_mode: str
    currency: str
    product_summary: str | None
    container_numbers: str | None
    status: str
    assigned_reviewer_id: str | None
    is_archived: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
