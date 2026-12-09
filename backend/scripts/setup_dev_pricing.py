"""Add example local rates for API development, not commercial pricing.

Run from backend/: python -m scripts.setup_dev_pricing
All rates below are examples only and should be configurable in production.
"""
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.core import GamingCentre, PricingRule

RATES = {"PC": "80.00", "PLAYSTATION": "120.00", "XBOX": "100.00"}

with SessionLocal.begin() as db:
    centres = db.scalars(select(GamingCentre).limit(2)).all()
    if len(centres) != 1:
        raise SystemExit("Expected exactly one centre. Run scripts.setup_dev_centre first.")
    centre = centres[0]
    for platform, rate in RATES.items():
        existing = db.scalar(select(PricingRule.id).where(
            PricingRule.centre_id == centre.id,
            PricingRule.station_id.is_(None),
            PricingRule.platform == platform,
            PricingRule.player_count_min == 1,
            PricingRule.player_count_max == 1,
            PricingRule.is_active.is_(True),
        ).limit(1))
        if existing:
            print(f"{platform}: active pricing rule exists; unchanged")
            continue
        db.add(PricingRule(
            centre_id=centre.id, platform=platform,
            player_count_min=1, player_count_max=1,
            hourly_rate=rate, priority=0, is_active=True,
        ))
        print(f"{platform}: example rate ₹{rate}/hour added")
