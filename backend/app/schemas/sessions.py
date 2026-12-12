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
    payment_status: Literal["UNPAID", "RECORDED"] = "UNPAID"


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


class PrepaidStartRequest(PrepaidQuoteRequest):
    payment_method: Literal["CASH", "UPI", "CARD"]
    payment_confirmed: Literal[True] = Field(
        description="Staff manually confirms payment already received; not gateway verification"
    )
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class PrepaidStartedSession(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: Literal["ACTIVE"]
    billing_mode: Literal["PREPAID"]
    started_at: datetime
    duration_minutes: int
    purchased_seconds: int
    prepaid_amount: Decimal
    payment_method: str
    payment_status: Literal["RECORDED"] = "RECORDED"


class PrepaidRemaining(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: str
    purchased_seconds: int
    consumed_seconds: int
    remaining_seconds: int
    raw_remaining_seconds: int
    overtime_seconds: int
    alert_state: Literal["NONE", "NORMAL", "EXPIRING_SOON", "EXPIRED"]
    warning_level: Literal["NONE", "FIVE_MINUTES", "ONE_MINUTE", "EXPIRED"]
    expired: bool
    prepaid_amount: Decimal
    server_time: datetime


class PrepaidExtensionRequest(BaseModel):
    additional_minutes: int = Field(ge=1, le=1440)
    payment_method: Literal["CASH", "UPI", "CARD"]
    payment_confirmed: Literal[True] = Field(
        description="Staff confirms actual receipt; not verified with payment provider"
    )
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class PrepaidExtensionResult(BaseModel):
    session_id: int
    station_id: int
    station_code: str
    status: Literal["ACTIVE", "PAUSED"]
    added_minutes: int
    added_charge: Decimal
    total_purchased_seconds: int
    total_prepaid_amount: Decimal
    payment_method: str
    payment_status: Literal["RECORDED"] = "RECORDED"
