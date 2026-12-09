"""Initial persistence model for the Gaming Arena Manager database.

This is a draft schema, not a finalized production migration. All timestamps
are UTC-normalized by the application; MySQL DATETIME has no timezone storage.
Amounts use Decimal via Numeric, never float.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Computed, DateTime,
    ForeignKey, ForeignKeyConstraint, Index, Integer, Numeric, String,
    Text, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    """Return a naive UTC value for cross-dialect DATETIME storage."""
    from datetime import timezone
    return datetime.now(timezone.utc).replace(tzinfo=None)


class GamingCentre(Base):
    __tablename__ = "gaming_centres"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class CentreUser(Base):
    __tablename__ = "centre_users"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(20), default="STAFF")
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    __table_args__ = (UniqueConstraint("centre_id", "user_id"),)


class Station(Base):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    station_code: Mapped[str] = mapped_column(String(40))
    display_name: Mapped[str] = mapped_column(String(100))
    platform: Mapped[str] = mapped_column(String(20))  # PC, PLAYSTATION, XBOX
    operational_status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        UniqueConstraint("centre_id", "station_code"),
        UniqueConstraint("centre_id", "id"),
        CheckConstraint("operational_status IN ('ACTIVE','MAINTENANCE','RETIRED')"),
        CheckConstraint("platform IN ('PC','PLAYSTATION','XBOX')"),
    )


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    name: Mapped[str] = mapped_column(String(120))
    phone_number: Mapped[str | None] = mapped_column(String(25), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        UniqueConstraint("centre_id", "phone_number"),
        UniqueConstraint("centre_id", "id"),
    )


class PricingRule(Base):
    __tablename__ = "pricing_rules"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    station_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    platform: Mapped[str | None] = mapped_column(String(20), nullable=True)
    player_count_min: Mapped[int] = mapped_column(Integer, default=1)
    player_count_max: Mapped[int] = mapped_column(Integer, default=1)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    priority: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (
        UniqueConstraint("centre_id", "id"),
        ForeignKeyConstraint(["centre_id", "station_id"], ["stations.centre_id", "stations.id"]),
        CheckConstraint("hourly_rate >= 0"),
        CheckConstraint("player_count_min >= 1 AND player_count_max >= player_count_min"),
    )


class VisitSession(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    customer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    previous_session_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    billing_mode: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    planned_end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    purchased_seconds: Mapped[int] = mapped_column(Integer, default=0)
    station_subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    addons_subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    __table_args__ = (
        UniqueConstraint("centre_id", "id"),
        ForeignKeyConstraint(["centre_id", "customer_id"], ["customers.centre_id", "customers.id"]),
        ForeignKeyConstraint(["centre_id", "previous_session_id"], ["sessions.centre_id", "sessions.id"]),
        CheckConstraint("billing_mode IN ('PREPAID','POSTPAID')"),
        CheckConstraint("status IN ('ACTIVE','PAUSED','COMPLETED','CANCELLED','DISPUTED')"),
        CheckConstraint("station_subtotal >= 0 AND addons_subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND grand_total >= 0"),
    )


class SessionSegment(Base):
    __tablename__ = "session_segments"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    session_id: Mapped[int] = mapped_column(BigInteger)
    station_id: Mapped[int] = mapped_column(BigInteger)
    pricing_rule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    player_count: Mapped[int] = mapped_column(Integer, default=1)
    applied_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    billable_seconds: Mapped[int] = mapped_column(Integer, default=0)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_paused_seconds: Mapped[int] = mapped_column(Integer, default=0)
    segment_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    open_station_guard: Mapped[int | None] = mapped_column(
        BigInteger, Computed("CASE WHEN ended_at IS NULL THEN station_id ELSE NULL END", persisted=True)
    )
    open_session_guard: Mapped[int | None] = mapped_column(
        BigInteger, Computed("CASE WHEN ended_at IS NULL THEN session_id ELSE NULL END", persisted=True)
    )
    __table_args__ = (
        ForeignKeyConstraint(["centre_id", "session_id"], ["sessions.centre_id", "sessions.id"]),
        ForeignKeyConstraint(["centre_id", "station_id"], ["stations.centre_id", "stations.id"]),
        ForeignKeyConstraint(["centre_id", "pricing_rule_id"], ["pricing_rules.centre_id", "pricing_rules.id"]),
        UniqueConstraint("centre_id", "open_station_guard"),
        UniqueConstraint("centre_id", "open_session_guard"),
        CheckConstraint("player_count >= 1 AND applied_hourly_rate >= 0 AND billable_seconds >= 0 AND total_paused_seconds >= 0 AND segment_charge >= 0"),
    )


class SessionEvent(Base):
    __tablename__ = "session_events"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    session_id: Mapped[int] = mapped_column(BigInteger)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(30))
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        ForeignKeyConstraint(["centre_id", "session_id"], ["sessions.centre_id", "sessions.id"]),
    )


class Shift(Base):
    __tablename__ = "shifts"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    opening_cash: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    expected_cash: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    actual_cash_counted: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    variance_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    __table_args__ = (UniqueConstraint("centre_id", "id"),)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    session_id: Mapped[int] = mapped_column(BigInteger)
    shift_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    method: Mapped[str] = mapped_column(String(20))
    payment_type: Mapped[str] = mapped_column(String(20), default="PAYMENT")
    idempotency_key: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="COMPLETED")
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        UniqueConstraint("centre_id", "id"),
        UniqueConstraint("centre_id", "idempotency_key"),
        ForeignKeyConstraint(["centre_id", "session_id"], ["sessions.centre_id", "sessions.id"]),
        ForeignKeyConstraint(["centre_id", "shift_id"], ["shifts.centre_id", "shifts.id"]),
        CheckConstraint("amount > 0"),
    )


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    payment_id: Mapped[int] = mapped_column(BigInteger)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(String(255))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        UniqueConstraint("centre_id", "idempotency_key"),
        ForeignKeyConstraint(["centre_id", "payment_id"], ["payments.centre_id", "payments.id"]),
        CheckConstraint("amount > 0"),
    )


class Addon(Base):
    __tablename__ = "addons_catalog"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    item_name: Mapped[str] = mapped_column(String(120))
    current_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (
        UniqueConstraint("centre_id", "id"),
        CheckConstraint("current_price >= 0"),
    )


class SessionAddon(Base):
    __tablename__ = "session_addons"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    session_id: Mapped[int] = mapped_column(BigInteger)
    addon_id: Mapped[int] = mapped_column(BigInteger)
    item_name_at_sale: Mapped[str] = mapped_column(String(120))
    unit_price_at_sale: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        ForeignKeyConstraint(["centre_id", "session_id"], ["sessions.centre_id", "sessions.id"]),
        ForeignKeyConstraint(["centre_id", "addon_id"], ["addons_catalog.centre_id", "addons_catalog.id"]),
        CheckConstraint("quantity > 0 AND unit_price_at_sale >= 0"),
    )


class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    shift_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    description: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    incurred_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        ForeignKeyConstraint(["centre_id", "shift_id"], ["shifts.centre_id", "shifts.id"]),
        CheckConstraint("amount >= 0"),
    )


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, 'sqlite'), primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("gaming_centres.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


Index("ix_sessions_centre_status", VisitSession.centre_id, VisitSession.status)
Index("ix_segment_centre_station", SessionSegment.centre_id, SessionSegment.station_id)
Index("ix_payment_centre_session", Payment.centre_id, Payment.session_id)
