# Gaming Arena Manager — Database Design (v1 Draft)

## Deployment
Each shop installs the software on one Windows counter PC. One local MySQL instance serves the centre and dashboard over LAN. No MySQL installation on gaming PCs, PlayStation, or Xbox. Internet is not required for normal operation.

The schema includes centre IDs for future multi-centre products. Centre-scoped foreign keys and authorization must prevent cross-centre access.

## Confirmed product decisions
- Customer registration is optional; walk-ins are supported.
- Sessions support both PREPAID and POSTPAID billing.
- Rates may vary by platform, station and player-count tier.
- Staff decide whether a transfer preserves the session or starts a new one.
- Multi-centre data model, with local-first deployments.
- Store UTC timestamps. Money uses DECIMAL, never FLOAT.
- Retire stations, do not delete history.
- All live timing decisions and amounts are calculated by the backend.

## Proposed tables
| Table | Purpose | Key references |
| --- | --- | --- |
| gaming_centres | Store each gaming centre and its settings/timezone | — |
| users | Staff login identities | — |
| centre_users | Staff membership and role at a centre | gaming_centres, users |
| stations | PCs, PS, Xbox stations, with active/retired flags | gaming_centres |
| customers | Optional registered customers | gaming_centres |
| pricing_rules | Rate rules by type/station/player count and effective period | gaming_centres, stations (nullable) |
| sessions | Customer visit, billing mode, lifecycle, totals | gaming_centres, customers (nullable) |
| session_segments | Individual playing intervals, station/rate snapshot/players | sessions, stations |
| session_events | Immutable timeline of pause/resume/transfer/etc. | sessions, users (nullable) |
| payments | Split and partial payments: cash/UPI/card/etc. | sessions, shifts (nullable) |
| refunds | Refund entries linked to original payments | payments, sessions |
| addons_catalog | Shop's snacks/accessories/services | gaming_centres |
| session_addons | Purchased add-ons, price snapshots | sessions, addons_catalog |
| expenses | Shop expense reporting | gaming_centres, shifts (nullable) |
| shifts | Counter staff shifts and cash reconciliation | gaming_centres, users |
| activity_logs | Security and administrative audit trail | gaming_centres, users (nullable) |

## Core relationships
- A centre has many stations, customers, pricing rules and sessions.
- A user belongs to one or more centres through centre_users.
- A session has many station segments, events, payments and add-on entries.
- A refund references the payment being refunded.
- Station transfer that preserves a session closes one segment and opens another.
- Transfer that starts a new session completes the old session and creates a new one, linking them for traceability.

## Invariants to enforce
1. Never allow two open segments on the same station.
2. Never allow two open segments in the same session.
3. Every station, segment, price rule and payment must belong to the same centre as its parent session.
4. Amounts must be nonnegative where appropriate; refunds must not exceed eligible receipts.
5. Once billed, rate snapshots and payment records should not be silently modified. Corrections need events/audit.
6. Customer association is nullable to permit walk-ins.
7. Use idempotency keys for payment and session-ending operations to prevent duplicates.
8. Retired stations remain in historical reporting.
9. Log privileged cancellations, refunds and pricing changes.
10. Limit database credentials to least privilege and keep backups encrypted.

## Timer and pricing strategy
Store start/end timestamps in UTC; backend computes elapsed and billable time. The browser only renders a display timer. Segment records snapshot the applied rate and player count. Prepaid purchases, postpaid charges, deposits, and refunds are separately accounted for.

## Unresolved rules to settle before production migration
- Whether pausing reserves or frees a station, and whether staff may choose.
- Whether grace/slab rounding applies per segment or aggregated session.
- How unused prepaid time/refunds behave across station price changes.
- How discounts, taxes, and cancellations affect receipts.
- Whether transfers between centres are disallowed (recommended for v1).
- Unique index design for MySQL generated columns, plus transactional locking under concurrency.

## Build order
1. Specify final columns, keys, indexes and integrity checks.
2. Build SQLAlchemy models and Alembic migrations.
3. Implement session state machine with transactional concurrency tests.
4. Implement independently tested billing engine before accepting real payments.

This document is a design foundation, not yet an executable or production-verified database schema.
