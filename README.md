# Gaming Arena Manager 🎮

LAN-first gaming centre management software for gaming PCs, PlayStation, and Xbox.

## Planned features
- Add, edit, and retire stations
- Prepaid and postpaid sessions with pause, extension, and transfer support
- Flexible pricing, split payments, and optional customer registration
- Staff management, reports, shifts, and add-ons
- Tamil and English interface
- Multi-centre-ready database structure
- Works on a local network without internet
- Simple Windows installer for gaming centres

## Planned architecture
- **Counter PC:** FastAPI backend, MySQL, and web dashboard
- **Other devices:** Browser access on the same LAN
- **Consoles:** Managed in dashboard without installing anything on the console
- **Gaming PCs:** Optional agent in a future phase

## Project folders
- `backend/` — API, database, and services
- `frontend/` — Web dashboard and translations
- `pc-agent/` — Future optional Windows PC agent
- `docs/` — Specifications and decisions
- `scripts/` — Development and packaging scripts
- `tests/` — Tests

## Status
Initial repository structure. Database design and backend implementation come next.

Never commit secrets, real customer data, or production backups.
