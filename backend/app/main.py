"""Local development backend for Gaming Arena Manager.

The station dashboard and APIs are unauthenticated during this prototype.
Do not expose this server to the LAN or internet until authentication is added.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.stations import router as stations_router
from app.api.sessions import router as sessions_router

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(title="Gaming Arena Manager", version="0.4.0")
app.include_router(stations_router)
app.include_router(sessions_router)
app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")


@app.get("/", include_in_schema=False)
def dashboard():
    """Serve the first local station-management dashboard."""
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Basic readiness endpoint; database checks will be added later."""
    return {"status": "ok", "service": "gaming-arena-manager"}
