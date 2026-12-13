import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Product(BaseModel):
    name: str
    description: str
    price_usd: float


class StoreBuildout(BaseModel):
    """Structured output the model must return (enforced by the API's JSON schema mode)."""

    store_name: str
    tagline: str
    target_customer: str
    products: list[Product]
    storefront_sections: list[str]
    launch_checklist: list[str]


class AgentRunCreate(BaseModel):
    brief: str = Field(min_length=10, max_length=2000)


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    status: Literal["queued", "running", "succeeded", "failed"]
    brief: str
    output: StoreBuildout | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None
