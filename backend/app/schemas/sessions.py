"""Development-only gaming session request and response schemas."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class StartSessionRequest(BaseModel):
    station_id: int = Field(gt=0)
    player_count: int = Field(default=1, ge=1, le=16)
    billing_mode: Literal["POSTPAID"] = "POSTPAID"


class StartedSession(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: str
    billing_mode: str
    started_at: datetime
    hourly_rate: Decimal
    player_count: int


class SessionSummary(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: str
    started_at: datetime
    hourly_rate: Decimal
    player_count: int
