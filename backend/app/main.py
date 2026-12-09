"""Entry point for the Gaming Arena Manager local development API.

Station endpoints are unauthenticated for the initial local-only prototype.
Do not expose this development server to the LAN or internet.
"""

from fastapi import FastAPI

from app.api.stations import router as stations_router

app = FastAPI(title="Gaming Arena Manager", version="0.2.0")
app.include_router(stations_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Basic readiness endpoint; database checks will be added later."""
    return {"status": "ok", "service": "gaming-arena-manager"}
