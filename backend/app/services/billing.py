"""Pure, deterministic gaming-time billing calculations.

This is the initial exact-second, multi-rate calculation engine.
Policies for prepaid overtime, slab rounding, taxes and refunds will be added
only after they are defined and independently tested.

No database access or system clock calls are performed in this module.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


CURRENCY_QUANTUM = Decimal("0.01")
SECONDS_PER_HOUR = Decimal("3600")


@dataclass(frozen=True)
class ChargeableSegment:
    """Time spent gaming at a fixed, snapshotted hourly rate."""

    billable_seconds: int
    hourly_rate: Decimal

    def __post_init__(self) -> None:
        if type(self.billable_seconds) is not int or self.billable_seconds < 0:
            raise ValueError("billable_seconds must be a nonnegative integer")
        if not isinstance(self.hourly_rate, Decimal):
            raise TypeError("hourly_rate must be a Decimal")
        if not self.hourly_rate.is_finite() or self.hourly_rate < 0:
            raise ValueError("hourly_rate must be finite and nonnegative")


@dataclass(frozen=True)
class GamingCharge:
    """Calculated gaming charge before add-ons, discounts or taxes."""

    total_billable_seconds: int
    raw_amount: Decimal
    amount: Decimal


def calculate_gaming_charge(segments: list[ChargeableSegment]) -> GamingCharge:
    """Add exact-second charges, rounding once at the end to Indian paise.

    Example: 30 minutes at ₹120/hour + 15 minutes at ₹80/hour = ₹80.00.
    No billing increments, session minimums or grace periods are applied yet.
    """
    total_seconds = sum(segment.billable_seconds for segment in segments)
    raw = sum(
        (Decimal(segment.billable_seconds) * segment.hourly_rate / SECONDS_PER_HOUR
         for segment in segments),
        start=Decimal("0"),
    )
    return GamingCharge(
        total_billable_seconds=total_seconds,
        raw_amount=raw,
        amount=raw.quantize(CURRENCY_QUANTUM, rounding=ROUND_HALF_UP),
    )
