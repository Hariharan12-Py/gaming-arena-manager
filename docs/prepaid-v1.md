# Prepaid billing: milestone 1 (quote only)

The backend now supports `POST /api/sessions/prepaid/quote` to estimate the exact cost for 1–1440 minutes at the selected station's current pricing rule. Duration is always in minutes and prices use Decimal with paise rounding.

Request:
```json
{"station_id": 4, "player_count": 1, "duration_minutes": 30}
```

Response includes `quoted_amount`, `hourly_rate`, `currency=INR`, `payment_collected=false`, and `session_started=false`.

This is a **quote only**. No customer has prepaid, no session is created, no station is reserved, and the amount is not guaranteed for a later booking. Existing `/api/sessions/start` remains POSTPAID-only. Actual prepaid checkout, payment ledger, time-remaining display, extension, expiry enforcement, and overtime policy are future work. Do not claim this feature automatically stops PCs/consoles; consoles cannot be remotely shut down by this application.

Run: `python -m pytest tests/test_billing.py tests/test_session_api.py -q`. Expected 28 tests (23 previous, 5 new); local MySQL untouched. No new Alembic migration needed.


## Milestone 2: Operator-confirmed prepaid start and countdown

After showing a quote, and **only after a staff member independently confirms receipt of payment**, send `POST /api/sessions/prepaid/start`:

```json
{
  "station_id": 4,
  "player_count": 1,
  "duration_minutes": 30,
  "payment_method": "CASH",
  "payment_confirmed": true,
  "idempotency_key": "cash-local-test-00001"
}
```

The endpoint rechecks pricing and station occupancy under the station lock, creates an ACTIVE PREPAID session, stores purchased seconds on `sessions.purchased_seconds`, creates a Payment row and an audit event atomically. The payment key must be unique within a centre, and a duplicate request receives HTTP 409. **The server trusts staff confirmation and cannot verify physical cash, UPI bank settlement, or card terminal approval.** This is localhost-only development functionality, not a production cashier API.

Get remaining time with `GET /api/sessions/{session_id}/remaining`. It returns purchased seconds, consumed seconds, remaining seconds, `expired`, and server UTC time. Reloading the browser is safe, because the server computes the countdown from stored timestamps. Pausing freezes the balance and resuming continues it.

Ending prepaid sessions does **not** charge again: the paid price is retained in the session bill and the response says `payment_status=RECORDED` (not bank-verified). No automatic refunds for early endings, no extra overtime charges or time-extension yet. When `expired=true`, the station stays reserved and staff must manually end the session. Consoles cannot be automatically controlled from this API. Implement warning notifications, policy-based extensions and manual payment reconciliation before shop deployment.

### Upgrade and test

From `backend`:
```cmd
python -m pytest tests/test_billing.py tests/test_session_api.py -q
python -m alembic current
python -m alembic upgrade head
```

Expect **31 tests**, if all code passes. The next Alembic revision is `9b2f15c4d631` after pause tracking `7a91c83bd0e2`. Run database migration **only after tests pass** and verify the current revision first. This migration adds one nonnegative integer column to sessions; it does not delete old rows. Keep a database backup before migration if any non-demo records exist.


## Milestone 3: Extend purchased time

`POST /api/sessions/{session_id}/extend` adds paid playing minutes to an existing ACTIVE or PAUSED PREPAID session, preserving station allocation and the same session ID.

Example:
```json
{
  "additional_minutes": 30,
  "payment_method": "UPI",
  "payment_confirmed": true,
  "idempotency_key": "extension-test-12345"
}
```

- The extension price uses the **original snapshotted hourly rate** from the playing segment, not a newly changed price rule.
- Staff must have independently verified receipt; `payment_confirmed` is **not** payment-provider verification.
- In a single database transaction, the endpoint increments `purchased_seconds`, adds the extension charge to session totals, records an additional Payment, and logs an EXTEND event.
- Each attempt needs a distinct idempotency key. Reusing one fails with 409 (no additional charge/time). This is deliberately fail-closed, not a replay of a success response.
- The allowed extension is 1 to 1440 minutes; total purchased time is capped at 30 days.
- Paused sessions stay paused; their remaining balance rises without consuming minutes. Expired sessions with open segments can also be extended, but time may continue consuming immediately once resumed or while ACTIVE.
- Ending a prepaid session retains the summed prepaid amount, rather than charging for elapsed time again.
- The endpoint is local development only, without staff authentication or real bank/gateway reconciliation.
- No migration required for extension because `purchased_seconds`, payments, and events are already in the schema.

Run `python -m pytest tests/test_billing.py tests/test_session_api.py -q`; **34 passing tests expected** if the environment matches the previous 31-test milestone.
