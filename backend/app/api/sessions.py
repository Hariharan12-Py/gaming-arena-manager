"""Start and list *development-only* postpaid sessions.

Deliberately limited: no payment-gateway verification, transfer or authentication.
Access is restricted to the same PC until login/roles are implemented.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.stations import current_centre
from app.database.session import get_db
from app.models.core import Payment, PricingRule, SessionEvent, SessionSegment, Station, VisitSession, utc_now
from app.schemas.sessions import StartSessionRequest, StartedSession, SessionSummary, EndedSession, PrepaidQuoteRequest, PrepaidQuote, PrepaidStartRequest, PrepaidStartedSession, PrepaidRemaining, PrepaidExtensionRequest, PrepaidExtensionResult
from app.services.billing import ChargeableSegment, calculate_gaming_charge
from app.services.prepaid_alerts import calculate_prepaid_time_state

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
            VisitSession.status.in_(("ACTIVE", "PAUSED")),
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
        if visit is None or station is None or segment is None or visit.status not in ("ACTIVE", "PAUSED"):
            raise HTTPException(409, "Session is not active or is already ending")

        now = utc_now()
        elapsed = now - segment.started_at
        if elapsed.total_seconds() < 0:
            raise HTTPException(409, "Server time is earlier than session start; check system clock")
        paused_seconds = segment.total_paused_seconds
        if segment.paused_at is not None:
            ongoing_pause = (now - segment.paused_at).total_seconds()
            if ongoing_pause < 0:
                raise HTTPException(409, "Server time is earlier than pause time")
            paused_seconds += int(ongoing_pause)
        total_seconds = int(elapsed.total_seconds())
        seconds = total_seconds - paused_seconds
        if seconds < 0:
            raise HTTPException(409, "Paused time exceeds session duration")
        bill = calculate_gaming_charge([
            ChargeableSegment(seconds, segment.applied_hourly_rate)
        ])
        if visit.billing_mode == "PREPAID":
            # Purchased minutes are charged at checkout, not charged again at end.
            # Overtime is informational until an explicit policy is implemented.
            final_charge = visit.grand_total
        else:
            final_charge = bill.amount

        segment.total_paused_seconds = paused_seconds
        segment.paused_at = None
        segment.ended_at = now
        segment.billable_seconds = seconds
        segment.segment_charge = final_charge
        visit.ended_at = now
        visit.status = "COMPLETED"  # Gameplay ended; NOT evidence of payment.
        visit.station_subtotal = final_charge
        visit.grand_total = final_charge
        db.add(SessionEvent(
            centre_id=centre.id,
            session_id=visit.id,
            event_type="COMPLETE",
            metadata_json={"station_id": station.id, "billable_seconds": seconds,
                           "payment_recorded": visit.billing_mode == "PREPAID"},
            occurred_at=now,
        ))
        db.commit()
        return EndedSession(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status="COMPLETED",
            started_at=segment.started_at, ended_at=now,
            billable_seconds=seconds, hourly_rate=segment.applied_hourly_rate,
            gaming_charge=final_charge, grand_total=final_charge,
            payment_status="RECORDED" if visit.billing_mode == "PREPAID" else "UNPAID",
        )
    except Exception:
        db.rollback()
        raise


def locked_open_session(db: Session, centre_id: int, session_id: int):
    """Lock station before visit/segment; retain occupancy during pause."""
    station_id = db.scalar(
        select(SessionSegment.station_id)
        .where(
            SessionSegment.centre_id == centre_id,
            SessionSegment.session_id == session_id,
            SessionSegment.ended_at.is_(None),
        ).limit(1)
    )
    if station_id is None:
        found = db.scalar(select(VisitSession.id).where(
            VisitSession.centre_id == centre_id, VisitSession.id == session_id
        ))
        raise HTTPException(409 if found else 404,
                            "Session has no open segment" if found else "Session not found")
    station = db.scalar(select(Station).where(
        Station.centre_id == centre_id, Station.id == station_id
    ).with_for_update())
    visit = db.scalar(select(VisitSession).where(
        VisitSession.centre_id == centre_id, VisitSession.id == session_id
    ).with_for_update())
    segment = db.scalar(select(SessionSegment).where(
        SessionSegment.centre_id == centre_id,
        SessionSegment.session_id == session_id,
        SessionSegment.station_id == station_id,
        SessionSegment.ended_at.is_(None),
    ).with_for_update())
    if station is None or visit is None or segment is None:
        raise HTTPException(409, "Session is no longer on the selected station")
    return visit, segment, station


@router.post("/{session_id}/pause", response_model=SessionSummary)
def pause_session(session_id: int, db: Session = Depends(get_db)):
    """Freeze billable time but keep the station reserved."""
    centre = current_centre(db)
    try:
        visit, segment, station = locked_open_session(db, centre.id, session_id)
        if visit.status != "ACTIVE" or segment.paused_at is not None:
            raise HTTPException(409, "Only active sessions can be paused")
        now = utc_now()
        if now < segment.started_at:
            raise HTTPException(409, "Server clock moved backwards")
        segment.paused_at = now
        visit.status = "PAUSED"
        db.add(SessionEvent(
            centre_id=centre.id, session_id=visit.id,
            event_type="PAUSE", metadata_json={"station_id": station.id},
            occurred_at=now,
        ))
        db.commit()
        return SessionSummary(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status="PAUSED",
            started_at=segment.started_at, hourly_rate=segment.applied_hourly_rate,
            player_count=segment.player_count,
        )
    except Exception:
        db.rollback()
        raise


@router.post("/{session_id}/resume", response_model=SessionSummary)
def resume_session(session_id: int, db: Session = Depends(get_db)):
    """Accumulate elapsed pause time and resume billing."""
    centre = current_centre(db)
    try:
        visit, segment, station = locked_open_session(db, centre.id, session_id)
        if visit.status != "PAUSED" or segment.paused_at is None:
            raise HTTPException(409, "Only paused sessions can be resumed")
        now = utc_now()
        paused = (now - segment.paused_at).total_seconds()
        if paused < 0:
            raise HTTPException(409, "Server clock moved backwards")
        segment.total_paused_seconds += int(paused)
        segment.paused_at = None
        visit.status = "ACTIVE"
        db.add(SessionEvent(
            centre_id=centre.id, session_id=visit.id, event_type="RESUME",
            metadata_json={"station_id": station.id}, occurred_at=now,
        ))
        db.commit()
        return SessionSummary(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status="ACTIVE",
            started_at=segment.started_at, hourly_rate=segment.applied_hourly_rate,
            player_count=segment.player_count,
        )
    except Exception:
        db.rollback()
        raise


@router.post("/prepaid/quote", response_model=PrepaidQuote)
def prepaid_quote(payload: PrepaidQuoteRequest, db: Session = Depends(get_db)):
    """Compute a prepaid price without starting a session or recording payment.

    A quote is informational: checkout must atomically revalidate station and
    pricing, collect/record payment and reserve the station in a later milestone.
    """
    centre = current_centre(db)
    station = db.scalar(select(Station).where(
        Station.centre_id == centre.id, Station.id == payload.station_id
    ))
    if station is None:
        raise HTTPException(404, "Station not found")
    if station.operational_status != "ACTIVE":
        raise HTTPException(409, "Station is not operational")
    occupied = db.scalar(select(SessionSegment.id).where(
        SessionSegment.centre_id == centre.id,
        SessionSegment.station_id == station.id,
        SessionSegment.ended_at.is_(None),
    ).limit(1))
    if occupied is not None:
        raise HTTPException(409, "Station is already occupied")
    rate = applicable_price(db, centre.id, station, payload.player_count, utc_now())
    seconds = payload.duration_minutes * 60
    price = calculate_gaming_charge([
        ChargeableSegment(seconds, rate.hourly_rate)
    ]).amount
    return PrepaidQuote(
        station_id=station.id,
        station_code=station.station_code,
        player_count=payload.player_count,
        duration_minutes=payload.duration_minutes,
        hourly_rate=rate.hourly_rate,
        quoted_amount=price,
    )


@router.post("/prepaid/start", response_model=PrepaidStartedSession,
             status_code=status.HTTP_201_CREATED)
def start_prepaid_session(payload: PrepaidStartRequest, db: Session = Depends(get_db)):
    """Operator-confirmed offline payment + reservation in one DB transaction.

    CASH/UPI/CARD are staff-entered payment methods, not bank verification.
    Duplicate idempotency keys fail closed with 409 rather than double-recording.
    """
    centre = current_centre(db)
    try:
        existing_key = db.scalar(select(Payment.id).where(
            Payment.centre_id == centre.id,
            Payment.idempotency_key == payload.idempotency_key
        ))
        if existing_key is not None:
            raise HTTPException(409, "Payment idempotency key already used")
        station = db.scalar(select(Station).where(
            Station.centre_id == centre.id, Station.id == payload.station_id
        ).with_for_update())
        if station is None:
            raise HTTPException(404, "Station not found")
        if station.operational_status != "ACTIVE":
            raise HTTPException(409, "Station is not operational")
        occupied = db.scalar(select(SessionSegment.id).where(
            SessionSegment.centre_id == centre.id,
            SessionSegment.station_id == station.id,
            SessionSegment.ended_at.is_(None),
        ).limit(1))
        if occupied is not None:
            raise HTTPException(409, "Station is already occupied")
        now = utc_now()
        rule = applicable_price(db, centre.id, station, payload.player_count, now)
        purchased_seconds = payload.duration_minutes * 60
        charge = calculate_gaming_charge([
            ChargeableSegment(purchased_seconds, rule.hourly_rate)
        ]).amount
        if charge <= 0:
            raise HTTPException(422, "Free prepaid purchases are not supported by this checkout")
        visit = VisitSession(
            centre_id=centre.id, billing_mode="PREPAID", status="ACTIVE",
            started_at=now, purchased_seconds=purchased_seconds,
            station_subtotal=charge, grand_total=charge,
        )
        db.add(visit)
        db.flush()
        db.add(SessionSegment(
            centre_id=centre.id, session_id=visit.id, station_id=station.id,
            pricing_rule_id=rule.id, applied_hourly_rate=rule.hourly_rate,
            player_count=payload.player_count, started_at=now,
        ))
        db.add(Payment(
            centre_id=centre.id, session_id=visit.id, amount=charge,
            method=payload.payment_method, payment_type="PAYMENT",
            status="COMPLETED", idempotency_key=payload.idempotency_key,
            recorded_at=now,
        ))
        db.add(SessionEvent(
            centre_id=centre.id, session_id=visit.id, event_type="START",
            metadata_json={
                "station_id": station.id, "player_count": payload.player_count,
                "prepaid_minutes": payload.duration_minutes,
                "payment_method": payload.payment_method,
                "staff_confirmed_payment": True,
            },
            occurred_at=now,
        ))
        db.commit()
        return PrepaidStartedSession(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status="ACTIVE",
            billing_mode="PREPAID", started_at=now,
            duration_minutes=payload.duration_minutes,
            purchased_seconds=purchased_seconds, prepaid_amount=charge,
            payment_method=payload.payment_method,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Station occupied or duplicate payment idempotency key") from None
    except Exception:
        db.rollback()
        raise


@router.get("/{session_id}/remaining", response_model=PrepaidRemaining)
def prepaid_remaining(session_id: int, db: Session = Depends(get_db)):
    """Server-authoritative countdown snapshot; no auto-stop or extra charge."""
    centre = current_centre(db)
    row = db.execute(
        select(VisitSession, SessionSegment, Station)
        .join(SessionSegment, (SessionSegment.session_id == VisitSession.id)
              & (SessionSegment.centre_id == VisitSession.centre_id))
        .join(Station, (Station.id == SessionSegment.station_id)
              & (Station.centre_id == SessionSegment.centre_id))
        .where(VisitSession.centre_id == centre.id,
               VisitSession.id == session_id,
               SessionSegment.ended_at.is_(None))
    ).first()
    if row is None:
        raise HTTPException(404, "No open session with this ID")
    visit, segment, station = row
    if visit.billing_mode != "PREPAID":
        raise HTTPException(409, "Only prepaid sessions have purchased time")
    now = utc_now()
    if now < segment.started_at:
        raise HTTPException(409, "Server clock moved backwards")
    effective_end = segment.paused_at if segment.paused_at is not None else now
    if effective_end > now or effective_end < segment.started_at:
        raise HTTPException(409, "Invalid pause timestamp")
    elapsed = int((effective_end - segment.started_at).total_seconds())
    consumed = elapsed - segment.total_paused_seconds
    if consumed < 0:
        raise HTTPException(409, "Paused time exceeds elapsed gaming time")
    time_state = calculate_prepaid_time_state(
        visit.purchased_seconds, consumed, visit.status
    )
    return PrepaidRemaining(
        session_id=visit.id, station_id=station.id,
        station_code=station.station_code, status=visit.status,
        purchased_seconds=visit.purchased_seconds,
        consumed_seconds=consumed, remaining_seconds=time_state.remaining_seconds,
        raw_remaining_seconds=time_state.raw_remaining_seconds,
        overtime_seconds=time_state.overtime_seconds,
        alert_state=time_state.alert_state,
        warning_level=time_state.warning_level,
        expired=time_state.expired, prepaid_amount=visit.grand_total,
        server_time=now,
    )


@router.post("/{session_id}/extend", response_model=PrepaidExtensionResult)
def extend_prepaid_session(
    session_id: int, payload: PrepaidExtensionRequest,
    db: Session = Depends(get_db),
):
    """Add paid minutes to an existing active/paused prepaid session.

    Snapshots the original session hourly rate; records an independently
    staff-confirmed offline payment in the same database transaction.
    """
    centre = current_centre(db)
    try:
        # Lock station before session, matching start/pause/resume/end order.
        visit, segment, station = locked_open_session(db, centre.id, session_id)
        if visit.billing_mode != "PREPAID" or visit.status not in ("ACTIVE", "PAUSED"):
            raise HTTPException(409, "Only running or paused prepaid sessions can be extended")
        if db.scalar(select(Payment.id).where(
            Payment.centre_id == centre.id,
            Payment.idempotency_key == payload.idempotency_key,
        )) is not None:
            raise HTTPException(409, "Payment idempotency key already used")

        additional_seconds = payload.additional_minutes * 60
        if visit.purchased_seconds + additional_seconds > 30 * 86400:
            raise HTTPException(422, "Total purchased gaming time cannot exceed 30 days")
        charge = calculate_gaming_charge([
            ChargeableSegment(additional_seconds, segment.applied_hourly_rate)
        ]).amount
        if charge <= 0:
            raise HTTPException(422, "Extension price must be greater than zero")
        now = utc_now()
        if now < segment.started_at or (
            segment.paused_at is not None and now < segment.paused_at
        ):
            raise HTTPException(409, "Server clock moved backwards")

        visit.purchased_seconds += additional_seconds
        visit.station_subtotal += charge
        visit.grand_total += charge
        db.add(Payment(
            centre_id=centre.id, session_id=visit.id, amount=charge,
            method=payload.payment_method, payment_type="PAYMENT",
            status="COMPLETED", idempotency_key=payload.idempotency_key,
            recorded_at=now,
        ))
        db.add(SessionEvent(
            centre_id=centre.id, session_id=visit.id,
            event_type="EXTEND",
            metadata_json={
                "station_id": station.id,
                "added_minutes": payload.additional_minutes,
                "added_amount": str(charge),
                "payment_method": payload.payment_method,
                "staff_confirmed_payment": True,
            },
            occurred_at=now,
        ))
        db.commit()
        return PrepaidExtensionResult(
            session_id=visit.id, station_id=station.id,
            station_code=station.station_code, status=visit.status,
            added_minutes=payload.additional_minutes,
            added_charge=charge,
            total_purchased_seconds=visit.purchased_seconds,
            total_prepaid_amount=visit.grand_total,
            payment_method=payload.payment_method,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate payment idempotency key or invalid extension") from None
    except Exception:
        db.rollback()
        raise
