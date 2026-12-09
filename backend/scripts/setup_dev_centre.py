"""Create one development centre if the database has none.

Run from backend/: python -m scripts.setup_dev_centre
Requires Alembic migration to have already run successfully.
"""

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.core import GamingCentre

with SessionLocal.begin() as db:
    existing = db.scalars(select(GamingCentre).limit(2)).all()
    if len(existing) > 1:
        raise SystemExit("Multiple centres exist; refusing to select one automatically.")
    if existing:
        print(f"Using existing development centre #{existing[0].id}: {existing[0].name}")
    else:
        centre = GamingCentre(name="Gaming Arena Demo", timezone="Asia/Kolkata", settings={})
        db.add(centre)
        db.flush()
        print(f"Created development centre #{centre.id}: {centre.name}")
