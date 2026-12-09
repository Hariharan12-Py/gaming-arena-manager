"""Start and list *development-only* postpaid sessions.

Deliberately limited: no billing checkout, prepaid, pause/resume or authentication.
Access is restricted to the same PC until login/roles are implemented.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.stations import current_centre
from app.database.session import get_db
from app.models.core import PricingRule, SessionEvent, SessionSegment, Station, VisitSession, utc_now
from app.schemas.sessions import StartSessionRequest, StartedSession, SessionSummary, EndedSession
from app.services.billing import ChargeableSegment, calculate_gaming_charge

router = APIRouter(prefix="/api/sessions", tags=["Sessions (development only)"])


def applicable_price(db: Session, centre_id: int, station: Station, players: int, now):
    """Resolve one matching rate with stable ordering; reject ambiguous equally ranked rules."""
    matches = db.scalars(
        select(PricingRule).where(
            PricingRule.centre_id == centre_id,
            PricingRule.is_active.is_(True),
            or_(PricingRule.station_id == station.id, PricingRule.station_id.is_(None)),
            or_(PricingRule.platform == station.platform, PricingRule.platform.is_(None)),
            PricingRule.player_count_min <= players,
            PricingRule.player_count_max >= players,
            or_(PricingRule.valid_from.is_(None), PricingRule.valid_from <= now),
            or_(PricingRule.valid_until.is_(None), PricingRule.valid_until > now),
        )
    ).all()
    if not matches:
        raise HTTPException(422, "No active pricing rule matches this station and player count")
    # Station-specific rate wins over platform/default, then explicit priority.
    matches.sort(key=lambda r: (r.station_id == station.id, r.platform == station.platform, r.priority, -r.id), reverse=True)
    best = matches[0]
    if len(matches) > 1 and (
        matches[1].station_id == station.id,
        matches[1].platform == station.platform,
        matches[1].priority,
    ) == (best.station_id == station.id, best.platform == station.platform, best.priority):
        raise HTTPException(409, "Ambiguous pricing rules; fix overlapping rules before starting")
    return best


@router.post("/start", response_model=StartedSession, status_code=status.HTTP_201_CREATED)
def start_session(payload: StartSessionRequest, db: Session = Depends(get_db)):
    centre = current_centre(db)
    try:
        # MySQL/InnoDB row lock serializes simultaneous starts and station maintenance.
        station = db.scalar(
            select(Station).where(
                Station.id == payload.station_id, Station.centre_id == centre.id
            ).with_for_update()
        )
        if station is None:
            raise HTTPException(404, "Station not found")
        if station.operational_status != "ACTIVE":
            raise HTTPException(409, "Station is not operational")
        existing = db.scalar(
            select(SessionSegment.id).where(
                SessionSegment.centre_id == centre.id,
                SessionSegment.station_id == station.id,
                SessionSegment.ended_at.is_(None),
            ).limit(1)
        )
        if existing is not None:
            raise HTTPException(409, "Station is already occupied")
        now = utc_now()
        rule = applicable_price(db, centre.id, station, payload.player_count, now)
        visit = VisitSession(
            centre_id=centre.id, billing_mode="POSTPAID", status="ACTIVE",
            started_at=now,
        )
        db.add(visit)
        db.flush()
        segment = SessionSegment(
            centre_id=centre.id, session_id=visit.id, station_id=station.id,
            pricing_rule_id=rule.id, applied_hourly_rate=rule.hourly_rate,
            player_count=payload.player_count, started_at=now,
        )
        db.add(segment)
        db.add(SessionEvent(
            centre_id=centre.id, session_id=visit.id, event_type="START",
            metadata_json={"station_id": station.id, "player_count": payload.player_count},
            occurred_at=now,
        ))
        db.commit()
        return StartedSession(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status=visit.status,
            billing_mode=visit.billing_mode, started_at=now,
            hourly_rate=rule.hourly_rate, player_count=payload.player_count,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Station has already been allocated or another constraint failed") from None
    except Exception:
        db.rollback()
        raise


@router.get("/active", response_model=list[SessionSummary])
def active_sessions(db: Session = Depends(get_db)):
    centre = current_centre(db)
    rows = db.execute(
        select(VisitSession, SessionSegment, Station)
        .join(SessionSegment, (SessionSegment.session_id == VisitSession.id)
              & (SessionSegment.centre_id == VisitSession.centre_id))
        .join(Station, (Station.id == SessionSegment.station_id)
              & (Station.centre_id == SessionSegment.centre_id))
        .where(
            VisitSession.centre_id == centre.id,
            VisitSession.status == "ACTIVE",
            SessionSegment.ended_at.is_(None),
        )
        .order_by(VisitSession.id)
    ).all()
    return [
        SessionSummary(
            session_id=s.id, station_id=seg.station_id,
            station_code=station.station_code, status=s.status,
            started_at=seg.started_at, hourly_rate=seg.applied_hourly_rate,
            player_count=seg.player_count,
        )
        for s, seg, station in rows
    ]


@router.post("/{session_id}/end", response_model=EndedSession)
def end_session(session_id: int, db: Session = Depends(get_db)):
    """Stop gameplay, calculate the test bill, and free the station.

    This does NOT record or collect a payment. Existing time-based test sessions
    may have been running for a long time: use only for development.
    """
    centre = current_centre(db)
    try:
        # Discover the station, then lock it first, matching the start endpoint's
        # locking order. Re-check everything under the locks.
        station_id = db.scalar(
            select(SessionSegment.station_id)
            .where(SessionSegment.centre_id == centre.id,
                   SessionSegment.session_id == session_id,
                   SessionSegment.ended_at.is_(None))
            .limit(1)
        )
        if station_id is None:
            exists = db.scalar(select(VisitSession.status).where(
                VisitSession.centre_id == centre.id, VisitSession.id == session_id
            ))
            if exists is None:
                raise HTTPException(404, "Session not found")
            raise HTTPException(409, "Session has no open playing segment")

        station = db.scalar(
            select(Station).where(
                Station.centre_id == centre.id, Station.id == station_id
            ).with_for_update()
        )
        visit = db.scalar(
            select(VisitSession).where(
                VisitSession.centre_id == centre.id, VisitSession.id == session_id
            ).with_for_update()
        )
        segment = db.scalar(
            select(SessionSegment).where(
                SessionSegment.centre_id == centre.id,
                SessionSegment.session_id == session_id,
                SessionSegment.station_id == station_id,
                SessionSegment.ended_at.is_(None),
            ).with_for_update()
        )
        if visit is None or station is None or segment is None or visit.status != "ACTIVE":
            raise HTTPException(409, "Session is not active or is already ending")
        if visit.billing_mode != "POSTPAID":
            raise HTTPException(409, "Only postpaid test sessions can be ended currently")

        now = utc_now()
        elapsed = now - segment.started_at
        if elapsed.total_seconds() < 0:
            raise HTTPException(409, "Server time is earlier than session start; check system clock")
        seconds = elapsed.days * 86400 + elapsed.seconds
        # Explicitly use *active* seconds: pause/resume is not implemented yet.
        # Later, end-session will bill all completed segments, not just one.
        bill = calculate_gaming_charge([
            ChargeableSegment(seconds, segment.applied_hourly_rate)
        ])

        segment.ended_at = now
        segment.billable_seconds = seconds
        segment.segment_charge = bill.amount
        visit.ended_at = now
        visit.status = "COMPLETED"  # Gameplay ended; NOT evidence of payment.
        visit.station_subtotal = bill.amount
        visit.grand_total = bill.amount
        db.add(SessionEvent(
            centre_id=centre.id,
            session_id=visit.id,
            event_type="COMPLETE",
            metadata_json={"station_id": station.id, "billable_seconds": seconds,
                           "payment_recorded": False},
            occurred_at=now,
        ))
        db.commit()
        return EndedSession(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status="COMPLETED",
            started_at=segment.started_at, ended_at=now,
            billable_seconds=seconds, hourly_rate=segment.applied_hourly_rate,
            gaming_charge=bill.amount, grand_total=bill.amount,
            payment_status="UNPAID",
        )
    except Exception:
        db.rollback()
        raise
