# Session management — first start/end milestone

The POSTPAID development API supports:
- `POST /api/sessions/start`: station allocation with InnoDB locking and one-open-segment guard.
- `GET /api/sessions/active`: list sessions still playing **or paused**, both reserving a station.
- `POST /api/sessions/{session_id}/pause`: mark a session PAUSED and persist `paused_at` without releasing its station.
- `POST /api/sessions/{session_id}/resume`: add elapsed break time to `total_paused_seconds` and resume charging.
- `POST /api/sessions/{session_id}/end`: stop gameplay, bill elapsed whole seconds at the start-snapshotted rate, write COMPLETE event, and free the station.

## Important limitations
- **Development-only, localhost-only, unauthenticated.** Do not expose it to the LAN until staff authentication and authorization are implemented.
- **No money is collected by ending a session.** `status=COMPLETED` describes the gaming period; `payment_status=UNPAID` explicitly says the sample bill was not paid.
- No transfer, prepaid, grace, slabs, discounts, tax or refunds yet.
- End currently bills the one open segment, excluding whole seconds spent paused (including if ended while paused). Older test sessions are billed for all seconds since their start, including time while the computer was off; do not use for real customers.
- UTC wall-clock timestamps are used, with a backwards-clock sanity check; full power-loss recovery and clock anomaly detection remain future work.
- A retry to end an already-ended session receives HTTP 409 and does not charge it twice.

## Running automated tests
From `backend/`:
```cmd
pip install -r requirements-dev.txt
python -m pytest tests/test_billing.py tests/test_session_api.py -q
```

## Manual developer test
1. Make sure your initial database migration has already been applied and demo pricing configured.
2. Start Uvicorn bound to `127.0.0.1`.
3. In `/docs`, call `GET /api/sessions/active` to find an existing session ID.
4. Call `POST /api/sessions/{session_id}/end` with that ID. Confirm 200, `COMPLETED`, `grand_total`, `payment_status=UNPAID`.
5. Confirm `GET /api/sessions/active` no longer lists that session. Confirm the station accepts a new `POST /api/sessions/start`.

Pause tracking requires Alembic revision `7a91c83bd0e2` (down revision `6ccd28eb2e9f`). Run the new migration after confirming the original initial schema was already applied. Tests use isolated temporary SQLite and never touch MySQL.
