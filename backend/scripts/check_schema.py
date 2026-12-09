"""Verify SQLAlchemy can compile and create the draft schema in temporary SQLite.

Run from backend/: python -m scripts.check_schema
This never touches the shop's database and does not replace migration tests.
"""

from sqlalchemy import create_engine, event
from app.database.base import Base
import app.models  # noqa: F401

assert len(Base.metadata.tables) == 16, sorted(Base.metadata.tables)

engine = create_engine("sqlite:///:memory:")


@event.listens_for(engine, "connect")
def enforce_foreign_keys(dbapi_connection, _):
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


with engine.begin() as connection:
    Base.metadata.create_all(connection)

print("Draft schema created in temporary SQLite:", ", ".join(sorted(Base.metadata.tables)))
