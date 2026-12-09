# Prepaid billing: milestone 1 (quote only)

The backend now supports `POST /api/sessions/prepaid/quote` to estimate the exact cost for 1–1440 minutes at the selected station's current pricing rule. Duration is always in minutes and prices use Decimal with paise rounding.

Request:
```json
{"station_id": 4, "player_count": 1, "duration_minutes": 30}
```

Response includes `quoted_amount`, `hourly_rate`, `currency=INR`, `payment_collected=false`, and `session_started=false`.

This is a **quote only**. No customer has prepaid, no session is created, no station is reserved, and the amount is not guaranteed for a later booking. Existing `/api/sessions/start` remains POSTPAID-only. Actual prepaid checkout, payment ledger, time-remaining display, extension, expiry enforcement, and overtime policy are future work. Do not claim this feature automatically stops PCs/consoles; consoles cannot be remotely shut down by this application.

Run: `python -m pytest tests/test_billing.py tests/test_session_api.py -q`. Expected 28 tests (23 previous, 5 new); local MySQL untouched. No new Alembic migration needed.
