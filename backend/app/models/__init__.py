"""Import models so Alembic can discover the complete metadata."""

from app.models.core import (  # noqa: F401
    ActivityLog,
    Addon,
    CentreUser,
    Customer,
    Expense,
    GamingCentre,
    Payment,
    PricingRule,
    Refund,
    SessionAddon,
    SessionEvent,
    SessionSegment,
    Shift,
    Station,
    User,
    VisitSession,
)
