# Billing engine: first executable milestone

## Status
The first pure-Python calculator and automated tests are committed. This is
**not** a production checkout engine and is not yet wired to session APIs.

## Implemented
- Segment durations supplied as nonnegative whole active seconds.
- Hourly prices supplied as Python `Decimal` values, e.g. ₹120.00.
- Each segment may have a distinct rate (station change / player-count change).
- Sum exact proportional segment charges before rounding to ₹0.01, ROUND_HALF_UP.
- Idle/paused time is not billable when callers exclude it from active seconds.
- Calculation does not read the system clock, database, or HTTP state.

## Explicitly not implemented yet
- Real session start, pause, resume, transfer, extension, checkout.
- Time rounding/slab policies and grace/minimum charges.
- Prepaid allowance, overtime handling, partial payments, refunds.
- Add-ons, discounts, taxes, receipts, shifts.
- Saved billing snapshots and crash/clock-change recovery.
- Authorization and idempotency.

## Policy decisions for the future session engine
- Paused sessions should **reserve their station by default** in v1.
  This requires an occupancy guard independent of open playing segments, or
  retaining a guarded segment throughout a pause. Do not silently free it.
- Transfer is atomic: close the first station's interval and acquire the next.
- Billing must not auto-extend sessions based on browser timers.
- Ending gameplay is distinct from settling a remaining balance.
- Different rates after a transfer must be billed as snapshotted segments.
- Do not apply one rounded duration at the last station's rate to a mixed-rate
  session. Any slab policy needs a separately specified allocation rule.

## Local test command
From `backend/`, after `pip install -r requirements-dev.txt`:

```cmd
python -m pytest tests/test_billing.py -q
```
