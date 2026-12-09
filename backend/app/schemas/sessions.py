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


class EndedSession(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: Literal["COMPLETED"]
    started_at: datetime
    ended_at: datetime
    billable_seconds: int
    hourly_rate: Decimal
    gaming_charge: Decimal
    grand_total: Decimal
    payment_status: Literal["UNPAID"] = "UNPAID"


class PrepaidQuoteRequest(BaseModel):
    station_id: int = Field(gt=0)
    player_count: int = Field(default=1, ge=1, le=16)
    duration_minutes: int = Field(ge=1, le=1440, description="1 to 1440 minutes")


class PrepaidQuote(BaseModel):
    station_id: int
    station_code: str
    player_count: int
    duration_minutes: int
    hourly_rate: Decimal
    quoted_amount: Decimal
    currency: Literal["INR"] = "INR"
    payment_collected: Literal[False] = False
    session_started: Literal[False] = False
