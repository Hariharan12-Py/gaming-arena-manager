"""Pure server-side prepaid time and alert calculations.

The response can show 00:00 while raw time credit is negative. A paused
session never triggers an audible/visual alert, even if it was paused at zero.
"""

from dataclasses import dataclass
from typing import Literal

AlertState = Literal["NONE", "NORMAL", "EXPIRING_SOON", "EXPIRED"]
WarningLevel = Literal["NONE", "FIVE_MINUTES", "ONE_MINUTE", "EXPIRED"]


@dataclass(frozen=True)
class PrepaidTimeState:
    raw_remaining_seconds: int
    remaining_seconds: int
    overtime_seconds: int
    expired: bool
    alert_state: AlertState
    warning_level: WarningLevel


def calculate_prepaid_time_state(
    purchased_seconds: int, consumed_seconds: int, session_status: str
) -> PrepaidTimeState:
    if purchased_seconds < 0 or consumed_seconds < 0:
        raise ValueError("Purchased and consumed seconds must be nonnegative")
    raw = purchased_seconds - consumed_seconds
    remaining = max(raw, 0)
    overtime = max(-raw, 0)
    if session_status != "ACTIVE":
        alert: AlertState = "NONE"
        level: WarningLevel = "NONE"
    elif raw <= 0:
        alert, level = "EXPIRED", "EXPIRED"
    elif raw <= 60:
        alert, level = "EXPIRING_SOON", "ONE_MINUTE"
    elif raw <= 300:
        alert, level = "EXPIRING_SOON", "FIVE_MINUTES"
    else:
        alert, level = "NORMAL", "NONE"
    return PrepaidTimeState(
        raw_remaining_seconds=raw,
        remaining_seconds=remaining,
        overtime_seconds=overtime,
        expired=(raw <= 0),
        alert_state=alert,
        warning_level=level,
    )
