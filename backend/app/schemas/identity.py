import uuid
from datetime import datetime
from typing import Annotated

from pydantic import EmailStr, Field, SecretStr, field_validator, model_validator

from app.models.enums import RoleName
from app.schemas.common import Line, RequestModel, ResponseModel

Password = Annotated[SecretStr, Field(min_length=1, max_length=128)]
Phone = Annotated[str, Field(pattern=r"^\+?[0-9][0-9 \-]{5,18}$")]


Code = Annotated[SecretStr, Field(min_length=6, max_length=20)]


class LoginRequest(RequestModel):
    email: EmailStr
    password: Password
    code: Code | None = Field(None, description="Needed when two-step sign-in is on: from the app, or a backup code")


class MfaSetupRequest(RequestModel):
    password: Password


class MfaCodeRequest(RequestModel):
    code: Code


class MfaConfirmRequest(RequestModel):
    password: Password
    code: Code


class MfaStatus(ResponseModel):
    enabled: bool
    backup_codes_left: int


class MfaSetup(ResponseModel):
    secret: str
    uri: str
    qr: str


class BackupCodes(ResponseModel):
    backup_codes: list[str] = Field(description="Shown once")


class ChangePasswordRequest(RequestModel):
    current_password: Password
    new_password: Password


class ForgotPasswordRequest(RequestModel):
    email: EmailStr


class ResetPasswordRequest(RequestModel):
    token: Annotated[SecretStr, Field(min_length=20, max_length=200)]
    new_password: Password


class InstitutionRef(ResponseModel):
    id: uuid.UUID
    name: str


class Me(ResponseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: RoleName
    permissions: list[str]
    institution: InstitutionRef | None
    must_change_password: bool
    two_step_missing: bool


class TokenResponse(ResponseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginResponse(TokenResponse):
    must_change_password: bool


class InstitutionCreate(RequestModel):
    name: Annotated[Line, Field(max_length=200)]
    aicte_code: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9\-]{2,31}$")]
    state: Annotated[Line, Field(max_length=64)]
    city: Annotated[Line, Field(max_length=64)]
    address: Annotated[Line, Field(max_length=500)] | None = None
    contact_email: EmailStr
    contact_phone: Phone | None = None


class InstitutionUpdate(RequestModel):
    """Only the fields sent are changed. Institution admins may change contact details only."""
    name: Annotated[Line, Field(max_length=200)] | None = None
    state: Annotated[Line, Field(max_length=64)] | None = None
    city: Annotated[Line, Field(max_length=64)] | None = None
    is_active: bool | None = None
    address: Annotated[Line, Field(max_length=500)] | None = None
    contact_email: EmailStr | None = None
    contact_phone: Phone | None = None

    @model_validator(mode="after")
    def _check(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        for name in self.model_fields_set - {"address", "contact_phone"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


# Fields that identify an institution or grant access: AICTE side only.
INSTITUTION_RESTRICTED = frozenset({"name", "state", "city", "is_active"})


class InstitutionOut(ResponseModel):
    id: uuid.UUID
    name: str
    aicte_code: str
    state: str
    city: str
    address: str | None
    contact_email: str
    contact_phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class RoleAssignment(RequestModel):
    role: RoleName
    institution_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _membership(self):
        if (self.role == RoleName.INSTITUTION_ADMIN) != (self.institution_id is not None):
            raise ValueError("institution_id is required for institution_admin and not allowed for other roles")
        return self


class UserCreate(RoleAssignment):
    email: EmailStr
    full_name: Annotated[Line, Field(max_length=120)]


class UserUpdate(RequestModel):
    full_name: Annotated[Line, Field(max_length=120)] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _check(self):
        if not self.model_fields_set or any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("Send at least one non-null field to change")
        return self


class UserOut(ResponseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: RoleName
    institution: InstitutionRef | None
    is_active: bool
    must_change_password: bool
    mfa_enabled: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime

    @field_validator("role", mode="before")
    @classmethod
    def _role_name(cls, value):
        return getattr(value, "name", value) if not isinstance(value, str) else value


class UserWithPassword(ResponseModel):
    user: UserOut
    temporary_password: str = Field(description="Shown once. The user must replace it at first sign-in.")


class RoleOut(ResponseModel):
    name: RoleName
    label: str
    permissions: list[str]

    @field_validator("permissions", mode="before")
    @classmethod
    def _codes(cls, value):
        return sorted(getattr(p, "code", p) for p in value)
