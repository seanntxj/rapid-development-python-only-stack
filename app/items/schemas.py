from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=20_000)


class ItemOut(ItemIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    summary: str | None
    created_on: datetime
