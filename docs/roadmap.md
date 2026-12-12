# Gaming Arena Manager — milestone tracker

Updated: 2026-12-09. Last verified by developer on local Windows/MySQL prototype.
Status means **development proof-of-concept** unless specifically marked release-ready.

## Completed / demonstrated today
- [x] Repository and local Windows/FastAPI/MySQL setup.
- [x] Multi-centre-ready schema, SQLAlchemy models, Alembic migrations.
- [x] Add/edit/retire PC/PlayStation/Xbox stations.
- [x] Platform pricing, with per-station and player-count rule support in schema and resolver.
- [x] Postpaid: start, pause, resume, end, calculate exact-second bill.
- [x] Prepaid price quote.
- [x] Prepaid: staff-confirmed payment record, start, remaining-time query, pause, resume, end.
- [x] Prepaid: purchased-time extension, additional recorded payment and updated total.
- [x] Test suite expanded to 34 cases; previous 31 reported working, and extension manually verified by user. Run suite after each change; do not assume deployment readiness.
- [x] Demonstrated session #3 with 3600 purchased seconds and ₹80 prepaid total.

## Next session: 2026-12-10 — expiry alert milestone
- [x] Add server-derived warning levels at <= 5 min, <= 1 min, and expired.
- [x] Add temporary dashboard warning cards for ACTIVE and PAUSED prepaid sessions (15-second server polling).
- [x] Show remaining time and server-refreshed balance without client-side authority.
- [x] Add deterministic boundary tests, including paused/expired sessions and top-ups; browser reload behavior to smoke-test manually.
- [ ] Confirm manually on MySQL: end expired session safely, without double charging.

## Remaining backlog, in priority order
- [ ] Complete payment management: postpaid settlements, cash/UPI/card/split, refunds, idempotency, reconciliation.
- [ ] Editable admin pricing, player-count packages, discounts, overtime and expiry policy.
- [ ] Optional customer profiles and walk-in records.
- [ ] Staff authentication, roles, session security, audit review.
- [ ] Add-on inventory/sales, shifts and expenses.
- [ ] Reports: collection totals, station occupancy, session history and daily breakdowns.
- [ ] Tamil/English translation.
- [ ] UI/UX overhaul with Claude after functional backend; live station dashboard.
- [ ] One-click Windows installer, database service management, backup/restore and offline/LAN hardening.
- [ ] Integration tests, security review and pilot centre testing.
- [ ] Offline Ed25519 licensing: 14-day trial, ₹200/month, manual .gam renewals. **Deferred until after free pilot and Windows installer; see [offline licensing specification](offline-licensing-spec.md).**
- [ ] **LAST: PC ↔ console station transfer** (explicit user decision).

## Design decisions
- LAN-first architecture: counter PC runs FastAPI + MySQL; browser clients over LAN after authentication. No MySQL on each gaming station or console.
- Multi-centre-ready data model; one centre per development server currently.
- Sessions must remain server-authoritative, with Decimal currency and persisted time/pause state.
- Consoles are managed from the dashboard; no software installed on consoles.
- Customer registration optional; prepaid and postpaid both supported; pricing flexible.
- Station transfer deferred until final feature phase.

## Important prototype limits
- API is unauthenticated: **bind only to 127.0.0.1**. Do not deploy to a LAN or real shop yet.
- `payment_confirmed` means staff asserted receipt; **no bank verification or payment gateway**.
- Expiry is currently a computed boolean only. No audible/visual alerts, remote device lock, shutdown, or overtime billing.
- Prepaid end retains purchased charge; no refunds/overtime automation yet.
- Windows installer, automated backup/restore, production security and tested recovery remain unfinished.

## Tomorrow's first commands
```cmd
cd /d D:\gaming-arena-manager
git pull
cd backend
.venv\Scripts\activate
python -m pytest tests/test_billing.py tests/test_session_api.py -q
```

Next development task: expiry alerts and dashboard status. **Do not begin station transfer work.**


## Day 2 implementation checkpoint (committed; pending local verification)
- New `app/services/prepaid_alerts.py` computes `NORMAL`, `EXPIRING_SOON`, `EXPIRED` and `NONE`, including 5-minute and 1-minute warning levels.
- `GET /api/sessions/{session_id}/remaining` adds `raw_remaining_seconds`, `overtime_seconds`, `alert_state`, and `warning_level`. Existing `remaining_seconds` stays clamped at zero.
- Paused sessions return `alert_state=NONE` and preserve remaining time; expired paused sessions still have `expired=true` for accounting.
- Expired active sessions can be extended; new purchased seconds absorb existing overtime.
- Temporary dashboard displays prepaid warning cards and polls server every 15 seconds; **no audible notification yet** to avoid repeated sounds and autoplay problems.
- New unit + API boundary tests. Expected test count: **48** (34 previous + 14 new), pending developer verification.
- No migration required.
- Still localhost-only and unauthenticated: never expose port 8000 to gaming café LAN.
