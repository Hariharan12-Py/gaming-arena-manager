"""Integration checks using a temporary SQLite database; never touches MySQL."""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.core import GamingCentre, PricingRule, Station
from app import models as _models  # noqa: F401
import app.api.sessions as session_api


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite:///" + (tmp_path / "sessions-test.db").as_posix(),
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enforce_fks(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as db:
        centre = GamingCentre(name="Test Gaming Centre", settings={})
        db.add(centre)
        db.flush()
        db.add(Station(centre_id=centre.id, station_code="PC-T1",
                       display_name="Test PC", platform="PC"))
        db.add(PricingRule(centre_id=centre.id, platform="PC",
                           hourly_rate=Decimal("80.00"),
                           player_count_min=1, player_count_max=1))

    def override_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    base_time = datetime(2026, 12, 9, 10, 0, 0)
    monkeypatch.setattr(session_api, "utc_now", lambda: base_time)
    try:
        with TestClient(app) as test_client:
            yield test_client, base_time, monkeypatch
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_start_end_and_reallocate(client):
    api, start_time, monkeypatch = client
    payload = {"station_id": 1, "player_count": 1, "billing_mode": "POSTPAID"}

    started = api.post("/api/sessions/start", json=payload)
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]

    assert api.post("/api/sessions/start", json=payload).status_code == 409
    assert len(api.get("/api/sessions/active").json()) == 1

    monkeypatch.setattr(session_api, "utc_now",
                        lambda: start_time + timedelta(minutes=30))
    ended = api.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200, ended.text
    result = ended.json()
    assert result["status"] == "COMPLETED"
    assert result["billable_seconds"] == 1800
    assert Decimal(result["grand_total"]) == Decimal("40.00")
    assert result["payment_status"] == "UNPAID"

    assert api.get("/api/sessions/active").json() == []
    assert api.post(f"/api/sessions/{sid}/end").status_code == 409
    assert api.post("/api/sessions/start", json=payload).status_code == 201


def test_end_nonexistent_session(client):
    api, _, _ = client
    response = api.post("/api/sessions/99999/end")
    assert response.status_code == 404


def test_clock_moved_backwards_does_not_generate_negative_bill(client):
    api, start_time, monkeypatch = client
    started = api.post("/api/sessions/start", json={"station_id": 1})
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]
    monkeypatch.setattr(session_api, "utc_now",
                        lambda: start_time - timedelta(minutes=2))
    bad_end = api.post(f"/api/sessions/{sid}/end")
    assert bad_end.status_code == 409
    assert len(api.get("/api/sessions/active").json()) == 1
