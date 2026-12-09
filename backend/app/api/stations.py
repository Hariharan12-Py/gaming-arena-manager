"""Development-only station API. Must be protected with authentication before LAN use."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.core import GamingCentre, SessionSegment, Station
from app.schemas.stations import StationCreate, StationRead, StationUpdate

router = APIRouter(prefix="/api/stations", tags=["Stations (development only)"])


def current_centre(db: Session) -> GamingCentre:
    """Only allow a single configured local centre until authentication exists."""
    centres = db.scalars(select(GamingCentre).order_by(GamingCentre.id).limit(2)).all()
    if len(centres) != 1:
        raise HTTPException(status_code=503, detail="This development API requires exactly one centre. Run the dev centre setup script.")
    return centres[0]


def get_station(db: Session, centre_id: int, station_id: int) -> Station:
    station = db.scalar(select(Station).where(Station.id == station_id, Station.centre_id == centre_id))
    if station is None:
        raise HTTPException(status_code=404, detail="Station not found")
    return station


def has_open_segment(db: Session, centre_id: int, station_id: int) -> bool:
    return db.scalar(select(SessionSegment.id).where(
        SessionSegment.centre_id == centre_id,
        SessionSegment.station_id == station_id,
        SessionSegment.ended_at.is_(None),
    ).limit(1)) is not None


@router.get("", response_model=list[StationRead])
def list_stations(db: Session = Depends(get_db)):
    centre = current_centre(db)
    return db.scalars(select(Station).where(Station.centre_id == centre.id).order_by(Station.id)).all()


@router.post("", response_model=StationRead, status_code=status.HTTP_201_CREATED)
def create_station(payload: StationCreate, db: Session = Depends(get_db)):
    centre = current_centre(db)
    station = Station(centre_id=centre.id, station_code=payload.station_code.strip(),
                      display_name=payload.display_name.strip(), platform=payload.platform,
                      operational_status="ACTIVE")
    if not station.station_code or not station.display_name:
        raise HTTPException(status_code=422, detail="Station code and name cannot be blank")
    db.add(station)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Station code already exists") from None
    db.refresh(station)
    return station


@router.patch("/{station_id}", response_model=StationRead)
def update_station(station_id: int, payload: StationUpdate, db: Session = Depends(get_db)):
    centre = current_centre(db)
    station = get_station(db, centre.id, station_id)
    if station.operational_status == "RETIRED":
        raise HTTPException(status_code=409, detail="Retired stations cannot be edited")
    if payload.display_name is not None:
        station.display_name = payload.display_name.strip()
        if not station.display_name:
            raise HTTPException(status_code=422, detail="Station name cannot be blank")
    if payload.operational_status is not None:
        if payload.operational_status == "MAINTENANCE" and has_open_segment(db, centre.id, station_id):
            raise HTTPException(status_code=409, detail="Finish or transfer the active session first")
        station.operational_status = payload.operational_status
    db.commit()
    db.refresh(station)
    return station


@router.post("/{station_id}/retire", response_model=StationRead)
def retire_station(station_id: int, db: Session = Depends(get_db)):
    from app.models.core import utc_now

    centre = current_centre(db)
    station = get_station(db, centre.id, station_id)
    if station.operational_status == "RETIRED":
        return station
    if has_open_segment(db, centre.id, station_id):
        raise HTTPException(status_code=409, detail="Finish or transfer the active session first")
    station.operational_status = "RETIRED"
    station.retired_at = utc_now()
    db.commit()
    db.refresh(station)
    return station
