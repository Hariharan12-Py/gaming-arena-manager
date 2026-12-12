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


def test_pause_resume_excludes_break_and_reserves_station(client):
    api, start, monkeypatch = client
    payload = {"station_id": 1}
    response = api.post("/api/sessions/start", json=payload)
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]

    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=30))
    paused = api.post(f"/api/sessions/{sid}/pause")
    assert paused.status_code == 200, paused.text
    assert paused.json()["status"] == "PAUSED"
    assert api.post(f"/api/sessions/{sid}/pause").status_code == 409

    # Paused sessions still hold a protected, open station segment.
    assert api.post("/api/sessions/start", json=payload).status_code == 409
    active = api.get("/api/sessions/active")
    assert active.status_code == 200
    assert active.json()[0]["status"] == "PAUSED"

    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=40))
    resumed = api.post(f"/api/sessions/{sid}/resume")
    assert resumed.status_code == 200, resumed.text
    assert api.post(f"/api/sessions/{sid}/resume").status_code == 409

    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=60))
    finished = api.post(f"/api/sessions/{sid}/end")
    assert finished.status_code == 200, finished.text
    result = finished.json()
    assert result["billable_seconds"] == 3000
    assert Decimal(result["grand_total"]) == Decimal("66.67")
    assert api.post("/api/sessions/start", json=payload).status_code == 201


def test_end_while_paused_excludes_ongoing_pause(client):
    api, start, monkeypatch = client
    created = api.post("/api/sessions/start", json={"station_id": 1})
    sid = created.json()["session_id"]
    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=20))
    assert api.post(f"/api/sessions/{sid}/pause").status_code == 200
    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=70))
    ended = api.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200, ended.text
    assert ended.json()["billable_seconds"] == 1200
    assert Decimal(ended.json()["grand_total"]) == Decimal("26.67")


def test_resume_unknown_and_invalid_transitions(client):
    api, start, monkeypatch = client
    assert api.post("/api/sessions/999999/pause").status_code == 404
    assert api.post("/api/sessions/999999/resume").status_code == 404
    created = api.post("/api/sessions/start", json={"station_id": 1})
    sid = created.json()["session_id"]
    assert api.post(f"/api/sessions/{sid}/resume").status_code == 409
    monkeypatch.setattr(session_api, "utc_now", lambda: start + timedelta(minutes=1))
    assert api.post(f"/api/sessions/{sid}/pause").status_code == 200
    monkeypatch.setattr(session_api, "utc_now", lambda: start - timedelta(minutes=1))
    assert api.post(f"/api/sessions/{sid}/resume").status_code == 409
    assert api.get("/api/sessions/active").json()[0]["status"] == "PAUSED"


@pytest.mark.parametrize(("minutes", "expected"), [
    (30, "40.00"),
    (60, "80.00"),
    (75, "100.00"),
    (1, "1.33"),
])
def test_prepaid_price_quote(client, minutes, expected):
    api, _, _ = client
    response = api.post("/api/sessions/prepaid/quote", json={
        "station_id": 1, "player_count": 1, "duration_minutes": minutes,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert Decimal(data["quoted_amount"]) == Decimal(expected)
    assert data["currency"] == "INR"
    assert data["payment_collected"] is False
    assert data["session_started"] is False
    assert api.get("/api/sessions/active").json() == []


def test_prepaid_quote_rejects_invalid_duration_and_occupied_station(client):
    api, _, _ = client
    assert api.post("/api/sessions/prepaid/quote", json={
        "station_id": 1, "duration_minutes": 0
    }).status_code == 422
    assert api.post("/api/sessions/prepaid/quote", json={
        "station_id": 1, "duration_minutes": 1441
    }).status_code == 422
    assert api.post("/api/sessions/prepaid/quote", json={
        "station_id": 99999, "duration_minutes": 30
    }).status_code == 404
    assert api.post("/api/sessions/start", json={"station_id": 1}).status_code == 201
    assert api.post("/api/sessions/prepaid/quote", json={
        "station_id": 1, "duration_minutes": 30
    }).status_code == 409


def test_prepaid_payment_start_countdown_pause_resume_and_end(client):
    api, base, monkeypatch = client
    request = {
        "station_id": 1, "player_count": 1, "duration_minutes": 60,
        "payment_method": "CASH", "payment_confirmed": True,
        "idempotency_key": "cash-test-unique-001",
    }
    start = api.post("/api/sessions/prepaid/start", json=request)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    assert Decimal(start.json()["prepaid_amount"]) == Decimal("80.00")
    assert start.json()["payment_status"] == "RECORDED"
    assert api.post("/api/sessions/prepaid/start", json=request).status_code == 409
    assert len(api.get("/api/sessions/active").json()) == 1

    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=20))
    remaining = api.get(f"/api/sessions/{sid}/remaining")
    assert remaining.status_code == 200, remaining.text
    assert remaining.json()["remaining_seconds"] == 2400
    assert remaining.json()["expired"] is False
    assert api.post(f"/api/sessions/{sid}/pause").status_code == 200

    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=35))
    paused = api.get(f"/api/sessions/{sid}/remaining")
    assert paused.json()["remaining_seconds"] == 2400
    assert paused.json()["status"] == "PAUSED"
    assert api.post(f"/api/sessions/{sid}/resume").status_code == 200

    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=76))
    expired = api.get(f"/api/sessions/{sid}/remaining")
    assert expired.status_code == 200
    assert expired.json()["remaining_seconds"] == 0
    assert expired.json()["expired"] is True
    # Expiry is only an alert, NOT a remote shutdown or automatic charge.
    assert len(api.get("/api/sessions/active").json()) == 1

    end = api.post(f"/api/sessions/{sid}/end")
    assert end.status_code == 200, end.text
    assert end.json()["payment_status"] == "RECORDED"
    assert Decimal(end.json()["grand_total"]) == Decimal("80.00")
    assert end.json()["billable_seconds"] == 3660
    assert api.get("/api/sessions/active").json() == []


def test_prepaid_payment_confirmation_and_duration_required(client):
    api, base, _ = client
    request = {
        "station_id": 1, "duration_minutes": 30,
        "payment_method": "UPI", "payment_confirmed": False,
        "idempotency_key": "upi-duplicate-checked-001",
    }
    assert api.post("/api/sessions/prepaid/start", json=request).status_code == 422
    request["payment_confirmed"] = True
    request["duration_minutes"] = 0
    assert api.post("/api/sessions/prepaid/start", json=request).status_code == 422
    request["duration_minutes"] = 30
    created = api.post("/api/sessions/prepaid/start", json=request)
    assert created.status_code == 201, created.text
    # Reusing a payment key on a DIFFERENT station/duration is still forbidden.
    request["duration_minutes"] = 45
    assert api.post("/api/sessions/prepaid/start", json=request).status_code == 409
    assert api.post("/api/sessions/start", json={"station_id": 1}).status_code == 409


def test_prepaid_remaining_unsupported_for_postpaid(client):
    api, _, _ = client
    created = api.post("/api/sessions/start", json={"station_id": 1})
    sid = created.json()["session_id"]
    assert api.get(f"/api/sessions/{sid}/remaining").status_code == 409
    assert api.get("/api/sessions/999999/remaining").status_code == 404


def test_prepaid_extension_updates_balance_and_bill_without_duplicate_payment(client):
    api, base, monkeypatch = client
    started = api.post("/api/sessions/prepaid/start", json={
        "station_id": 1, "duration_minutes": 30, "payment_method": "CASH",
        "payment_confirmed": True, "idempotency_key": "prepaid-first-123",
    })
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]
    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=25))
    request = {
        "additional_minutes": 30, "payment_method": "UPI",
        "payment_confirmed": True, "idempotency_key": "prepaid-extra-123",
    }
    extended = api.post(f"/api/sessions/{sid}/extend", json=request)
    assert extended.status_code == 200, extended.text
    assert extended.json()["added_minutes"] == 30
    assert Decimal(extended.json()["added_charge"]) == Decimal("40.00")
    assert extended.json()["total_purchased_seconds"] == 3600
    assert Decimal(extended.json()["total_prepaid_amount"]) == Decimal("80.00")
    assert api.post(f"/api/sessions/{sid}/extend", json=request).status_code == 409

    remaining = api.get(f"/api/sessions/{sid}/remaining")
    assert remaining.status_code == 200
    assert remaining.json()["remaining_seconds"] == 2100
    assert Decimal(remaining.json()["prepaid_amount"]) == Decimal("80.00")

    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=40))
    ended = api.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200, ended.text
    assert Decimal(ended.json()["grand_total"]) == Decimal("80.00")
    assert ended.json()["payment_status"] == "RECORDED"
    assert api.post(f"/api/sessions/{sid}/extend", json={
        **request, "idempotency_key": "after-ending-123",
    }).status_code == 409


def test_prepaid_extension_on_paused_session_preserves_pause(client):
    api, base, monkeypatch = client
    started = api.post("/api/sessions/prepaid/start", json={
        "station_id": 1, "duration_minutes": 30, "payment_method": "CASH",
        "payment_confirmed": True, "idempotency_key": "pause-first-1234",
    })
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]
    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=10))
    assert api.post(f"/api/sessions/{sid}/pause").status_code == 200
    monkeypatch.setattr(session_api, "utc_now", lambda: base + timedelta(minutes=50))
    extended = api.post(f"/api/sessions/{sid}/extend", json={
        "additional_minutes": 15, "payment_method": "CARD",
        "payment_confirmed": True, "idempotency_key": "paused-extra-123",
    })
    assert extended.status_code == 200, extended.text
    assert extended.json()["status"] == "PAUSED"
    assert Decimal(extended.json()["added_charge"]) == Decimal("20.00")
    remaining = api.get(f"/api/sessions/{sid}/remaining").json()
    assert remaining["status"] == "PAUSED"
    assert remaining["remaining_seconds"] == 2100


def test_prepaid_extension_rejects_unconfirmed_or_postpaid(client):
    api, _, _ = client
    sid = api.post("/api/sessions/start", json={"station_id": 1}).json()["session_id"]
    request = {
        "additional_minutes": 30, "payment_method": "CASH",
        "payment_confirmed": True, "idempotency_key": "postpaid-extra-123",
    }
    assert api.post(f"/api/sessions/{sid}/extend", json=request).status_code == 409
    assert api.post("/api/sessions/999999/extend", json=request).status_code == 404
    assert api.post(f"/api/sessions/{sid}/extend", json={
        **request, "payment_confirmed": False
    }).status_code == 422
    assert api.post(f"/api/sessions/{sid}/extend", json={
        **request, "additional_minutes": 0
    }).status_code == 422


def test_remaining_api_alert_boundaries_pause_and_post_expiry_topup(client):
    api, base, monkeypatch = client
    created = api.post("/api/sessions/prepaid/start", json={
        "station_id": 1, "duration_minutes": 30, "payment_method": "CASH",
        "payment_confirmed": True, "idempotency_key": "alert-start-001",
    })
    assert created.status_code == 201, created.text
    sid = created.json()["session_id"]

    def snapshot(after_seconds):
        monkeypatch.setattr(
            session_api, "utc_now",
            lambda: base + timedelta(seconds=after_seconds),
        )
        response = api.get(f"/api/sessions/{sid}/remaining")
        assert response.status_code == 200, response.text
        return response.json()

    assert snapshot(1499)["alert_state"] == "NORMAL"     # 301 left
    assert snapshot(1500)["warning_level"] == "FIVE_MINUTES"
    assert snapshot(1740)["warning_level"] == "ONE_MINUTE"
    assert snapshot(1800)["alert_state"] == "EXPIRED"
    overdue = snapshot(1860)
    assert overdue["remaining_seconds"] == 0
    assert overdue["raw_remaining_seconds"] == -60
    assert overdue["overtime_seconds"] == 60

    # An extra 30 minutes absorbs the 60 seconds of overdue gameplay.
    extended = api.post(f"/api/sessions/{sid}/extend", json={
        "additional_minutes": 30, "payment_method": "CASH",
        "payment_confirmed": True, "idempotency_key": "alert-topup-002",
    })
    assert extended.status_code == 200, extended.text
    after = snapshot(1860)
    assert after["raw_remaining_seconds"] == 1740
    assert after["remaining_seconds"] == 1740
    assert after["overtime_seconds"] == 0
    assert after["alert_state"] == "NORMAL"

    paused = api.post(f"/api/sessions/{sid}/pause")
    assert paused.status_code == 200, paused.text
    paused_snapshot = snapshot(4000)
    assert paused_snapshot["remaining_seconds"] == 1740
    assert paused_snapshot["alert_state"] == "NONE"
    assert paused_snapshot["warning_level"] == "NONE"
