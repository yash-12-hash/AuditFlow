from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.auth import RoleName


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)
    country_code: str = Field(default="IN", min_length=2, max_length=2)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    organization_slug: str | None = None


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class OrganizationSummary(BaseModel):
    id: str
    name: str
    slug: str
    country_code: str
    is_demo: bool
    ai_processing_authorized: bool


class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_email_verified: bool
    role: str
    organization: OrganizationSummary
    last_login_at: datetime | None = None


class MemberCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    role: RoleName = RoleName.TRADE_OPERATOR


class MemberRoleUpdateRequest(BaseModel):
    role: RoleName
    is_active: bool = True


class MemberResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class OrganizationSettingsUpdate(BaseModel):
    ai_processing_authorized: bool | None = None
    ai_provider: str | None = None
    quantity_tolerance_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    weight_tolerance_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    retention_days: int | None = Field(default=None, ge=30, le=3650)


class OrganizationSettingsResponse(BaseModel):
    organization_id: str
    ai_processing_authorized: bool
    ai_provider: str
    quantity_tolerance_pct: float
    weight_tolerance_pct: float
    retention_days: int
