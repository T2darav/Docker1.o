import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# Keep in sync with apps/web/lib/validation.ts (the e2e test exercises both).
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


class _EmailNormalized(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower(cls, value: str) -> str:
        return value.lower()


class AccountCreate(_EmailNormalized):
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    display_name: str = Field(min_length=1, max_length=80)

    @field_validator("display_name")
    @classmethod
    def strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class Credentials(_EmailNormalized):
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    plan: Literal["free", "pro"]
    pro_until: datetime | None
    created_at: datetime
