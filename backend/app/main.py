"""Entry point for the Gaming Arena Manager local API."""

from fastapi import FastAPI

app = FastAPI(title="Gaming Arena Manager", version="0.1.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Basic readiness endpoint; database checks will be added later."""
    return {"status": "ok", "service": "gaming-arena-manager"}
