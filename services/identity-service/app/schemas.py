from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from supplyflow_common.auth import Role

from .models import CustomerType


def _text(max_length: int, min_length: int = 1):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
    ]


Email = Annotated[EmailStr, AfterValidator(str.lower)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9][0-9 ()-]{6,24}$")]
Password = Annotated[str, Field(min_length=10, max_length=128)]


class PatchModel(BaseModel):
    """PATCH body: absent fields are left alone, explicit nulls are rejected."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _no_nulls(self):
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class LoginIn(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=128)]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    email: Email
    full_name: _text(120, 2)
    role: Role
    password: Password


class UserUpdate(PatchModel):
    full_name: _text(120, 2) | None = None
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None


class Address(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    line1: _text(200, 3)
    city: _text(100, 2)
    postal_code: _text(20, 2)


class CustomerCreate(BaseModel):
    company_name: _text(160, 2)
    contact_person: _text(120, 2)
    email: Email
    phone: Phone
    customer_type: CustomerType
    billing_address: Address
    delivery_address: Address


class CustomerUpdate(PatchModel):
    company_name: _text(160, 2) | None = None
    contact_person: _text(120, 2) | None = None
    email: Email | None = None
    phone: Phone | None = None
    customer_type: CustomerType | None = None
    is_active: bool | None = None
    billing_address: Address | None = None
    delivery_address: Address | None = None


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    company_name: str
    contact_person: str
    email: str
    phone: str
    customer_type: CustomerType
    is_active: bool
    billing_address: Address | None
    delivery_address: Address | None
    created_at: datetime
    updated_at: datetime


class CustomerStats(BaseModel):
    total: int
    active: int
