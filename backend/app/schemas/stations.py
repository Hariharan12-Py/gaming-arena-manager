"""Input and output types for station management."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["PC", "PLAYSTATION", "XBOX"]
StationStatus = Literal["ACTIVE", "MAINTENANCE", "RETIRED"]


class StationCreate(BaseModel):
    station_code: str = Field(min_length=1, max_length=40)
    display_name: str = Field(min_length=1, max_length=100)
    platform: Platform


class StationUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    operational_status: Literal["ACTIVE", "MAINTENANCE"] | None = None


class StationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    station_code: str
    display_name: str
    platform: Platform
    operational_status: StationStatus
    retired_at: datetime | None
