# Offline Licensing Specification

**Project:** Gaming Arena Manager  
**Status:** Approved Architecture (Deferred to Pre-Commercial Milestone)  
**Target Pricing:** 14-day free trial, ₹200/month per gaming centre  
**Hosting & Connectivity Constraint:** ₹0 cloud infrastructure; 100% offline / LAN-first operation

> **Implementation status:** Specification only. No licensing code or payment collection is implemented by this document.

---

## 1. Overview & Roadmap Priority

Gaming Arena Manager uses **cryptographically signed offline licence files (`.gam`)** verified locally via an embedded **Ed25519** public key. This eliminates cloud server costs, protects shop margins, and ensures uninterrupted operation when internet connectivity is absent.

### Development Scheduling Rule
- **Do NOT implement during core MVP slices.** Complete core station management, prepaid/postpaid billing, expiry alerts, staff authentication, shift reports, and the Windows installer (`GamingArenaSetup.exe`) first.
- **Pilot Phase:** Run the initial pilot gaming centre as a free/founding pilot without licence enforcement.
- **Commercial Rollout:** Implement this specification right before onboarding paying centres #2–#10.

## 2. Cryptographic & File Format Standard

- **Signature Algorithm:** `Ed25519` (`cryptography.hazmat.primitives.asymmetric.ed25519`).
- **Key Isolation:**
  - The **32-byte Ed25519 public key** is embedded as a constant inside the compiled backend binary.
  - The **Ed25519 private signing key** must **never** be committed to `gaming-arena-manager` or packaged into `GamingArenaSetup.exe`. Store it only in an encrypted folder on the founder's laptop plus an offline encrypted USB backup.
- **Canonical Serialization:** Signatures are computed over deterministic UTF-8 JSON (`json.dumps(payload, sort_keys=True, separators=(",", ":"))`).

### Licence File Structure (`*.gam`)

```json
{
  "payload": {
    "license_id": "LIC-2026-00014",
    "sequence_number": 2,
    "installation_id": "GAM-9F4A-22C1-88B0",
    "centre_name": "Apex Gaming Lounge",
    "plan": "PRO_MONTHLY",
    "issued_at_utc": "2026-12-10T06:00:00Z",
    "valid_from_utc": "2026-12-10T06:00:00Z",
    "expires_at_utc": "2027-01-09T06:00:00Z",
    "grace_days": 7,
    "min_app_version": "1.0.0"
  },
  "signature": "<base64_encoded_64_byte_ed25519_signature>"
}
```

## 3. Hardware-Bound Installation Identity

To prevent simple copy-paste sharing of `.gam` files across different shops without collecting personal data, derive `installation_id` on first launch from machine identifiers:

- Windows MachineGuid (`HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid`)
- Motherboard UUID (`Win32_ComputerSystemProduct.UUID`)
- Primary system drive volume serial number

Formatting: Compute SHA-256 over the concatenated hardware values + application salt, format the first 12 hex characters as `GAM-XXXX-XXXX-XXXX`, and persist it in both the database and `%ProgramData%\GamingArenaManager\.state`.

**Hardware Replacement Policy:** If a shop replaces its counter PC or motherboard and its `installation_id` changes, the owner sends the new `installation_id` to support. The founder revokes the old `license_id` in the private issuance ledger and issues a free replacement `.gam` file for the remaining paid days.

## 4. Lifecycle States & Shop-Safe Restricted Mode

An expired licence must never interrupt active gaming sessions, block bill settlement, or lock owners out of their financial records.

| State | Trigger Condition | Allowed Operations | Blocked Operations |
|---|---|---|---|
| TRIAL | Within 14 days of initial installation (`sequence_number == 0`) | All features | None |
| ACTIVE | Valid signed licence and `now_utc <= expires_at_utc` | All features (displays subtle renewal reminder during final 3 days) | None |
| GRACE_PERIOD | `expires_at_utc < now_utc <= expires_at_utc + grace_days` (7 days) | All features + persistent top warning banner with installation ID | None |
| RESTRICTED | Past grace period OR `CLOCK_TAMPERED` detected | Pause/resume/extend/end active sessions, collect payments/refunds, view/print bills, export reports, run backups, import new `.gam` licence | Starting new sessions; adding new stations |

## 5. Renewal, Anti-Replay & Anti-Tamper Rules

- **Monotonic Sequence Numbers (Anti-Replay):**
  - Each renewal for an `installation_id` increments `sequence_number` (1, 2, 3...).
  - The backend stores `highest_sequence_seen`. Any uploaded `.gam` file where `sequence_number <= highest_sequence_seen` is rejected (`ERR_OLD_LICENSE_REPLAY`).
- **Renewal Date Extension Math:**
  - Early or Grace-Period Renewal (`now_utc <= existing_expires_at + grace_days`): Extend from the existing expiry (`new_expires_at = existing_expires_at + 30 days`) so early renewals never lose paid days.
  - Lapsed Renewal (`now_utc > existing_expires_at + grace_days`): Start fresh from activation (`new_expires_at = now_utc + 30 days`).
- **High-Water-Mark Clock Tamper Detection:**
  - Persist `last_verified_utc` in both the database and `%ProgramData%\GamingArenaManager\.state` on startup and periodic health checks.
  - If `now_utc < last_verified_utc - 300 seconds`, immediately transition to RESTRICTED (`CLOCK_TAMPERED`) until the Windows system clock is corrected.
- **Binary Packaging:** Package the backend using PyInstaller or Nuitka for `GamingArenaSetup.exe` so raw `.py` validation files are not trivially editable on counter PCs.

## 6. Database & API Architecture

Keep licensing isolated inside `backend/app/licensing/` so core billing services stay clean.

### Database Table: `license_state` (Single-Row Table)

| Column | Type | Constraints / Notes |
|---|---|---|
| id | Integer | Primary key (1) |
| installation_id | String(32) | NOT NULL, hardware-derived ID |
| active_license_id | String(64) | Nullable (NULL during trial) |
| highest_sequence_seen | Integer | NOT NULL, default 0 |
| plan | String(32) | NOT NULL, default `TRIAL_14D` |
| trial_started_at_utc | DateTime | NOT NULL, UTC timestamp |
| expires_at_utc | DateTime | NOT NULL, UTC timestamp |
| grace_days | Integer | NOT NULL, default 7 |
| last_verified_utc | DateTime | NOT NULL, high-water-mark clock guard |
| status | String(24) | TRIAL, ACTIVE, GRACE_PERIOD, RESTRICTED |
| tamper_reason | String(64) | Nullable (e.g. CLOCK_TAMPERED) |
| raw_license_json | Text | Nullable, last imported `.gam` payload |
| updated_at_utc | DateTime | NOT NULL |

### FastAPI Integration

- Guard dependency (`require_active_license`): Attach only to the start-new-session endpoint and add-new-station endpoint; check actual route names when implementing.
- Endpoints:
  - `GET /api/license/status` — Returns installation ID, status, plan, expiry, days remaining and tamper reason.
  - `POST /api/license/activate` — Validates uploaded `.gam` file signature, installation ID, sequence number and minimum app version; updates `license_state`; writes an `activity_logs` audit entry.

## 7. Founder Issuance Workflow (Private Local Tool)

Maintain a standalone script (`license_gen.py`) in a separate private directory outside the repository:

1. Customer completes 14-day trial (or approaches monthly renewal) and shares their installation ID plus ₹200 payment confirmation via WhatsApp.
2. Founder verifies that payment **actually arrived** through an approved payment method and runs `python license_gen.py --install-id GAM-XXXX-XXXX-XXXX --centre "Shop Name" --seq N --days 30`.
3. Tool signs the canonical JSON with the Ed25519 private key, writes `<shop_slug>_seq<N>.gam`, and logs issuance to a local `issued_licenses.csv` ledger.
4. Customer uploads the `.gam` file on the dashboard's Licence & Subscription screen.

## 8. Mandatory Automated Test Suite (`test_licensing.py`)

- Valid Activation: Signed `.gam` matching installation ID transitions TRIAL → ACTIVE and sets expiry.
- Tampered Payload Rejection: Altering a byte in expiry or plan fails Ed25519 verification (HTTP 400).
- Installation ID Mismatch: A licence for installation A cannot activate installation B.
- Replay Protection: Activating sequence 2 then re-importing sequence 1 or 2 is rejected.
- Early Renewal Extension: Renewing 4 days before expiry adds 30 days onto existing expiry rather than the current time.
- Clock Rollback Detection: Clock backwards > 5 minutes past the verification high-water mark triggers RESTRICTED (CLOCK_TAMPERED).
- Shop-Safe Restricted Mode: A new session receives HTTP 403; completion, payments and report/backup endpoints continue to work.

---

## 9. Implementation Review Notes (Open Questions; Not Yet Approved Changes)

These points require decisions before writing licensing code, and do not alter the approved architecture above:

1. **Offline revocation is not immediate.** Marking a licence revoked in the founder's private CSV cannot remotely disable an already-issued file at an offline shop. Replacement/revocation needs a realistic support policy; never promise instant remote revocation.
2. **Sequence-number re-import:** As specified, identical re-imports are rejected. Decide whether reinstalling the same valid licence on the same installation should succeed idempotently rather than producing an error; older sequences must remain rejected.
3. **Issuance-date consistency:** The private issuer cannot calculate `existing_expires_at` from `--days 30` alone. It needs the prior expiry from its issuance ledger and precise terms for early/grace/lapsed renewals. Consider what happens if the shop activates a renewal days after issuance.
4. **Trial rollback and reinstall:** Local DB and ProgramData markers can both be deleted or copied by an administrator. Hardware fingerprints, app salts, timestamps and binary compilation only deter casual abuse; they do not provide strong tamper-proofing.
5. **Hardware changes and privacy:** Some Windows identifiers may be absent or change with hardware/service. Handle missing identifiers and replacements, disclose local hardware identification, and avoid collecting unnecessary raw identifier values.
6. **Protect customer operations:** Audit every session-creating endpoint for enforcement, not just a literal `POST /api/sessions` route; preserve finish, pause/resume, bill settlement, reporting, backups and licence activation. Handle restricted-mode login carefully.
7. **Clock issues:** False positives after legitimate clock correction require a safe recovery/override procedure. Never irreversibly lock a shop.
8. **Trial expiry policy:** The TRIAL row currently lacks an explicit post-trial restriction rule; define when it enters restricted mode and whether a trial includes a grace period.
9. **Security is not encryption:** Ed25519 proves authenticity of the issuer's licence; the licence payload itself remains readable. Compilation is not an anti-tamper guarantee.
10. **Financial and legal setup:** ₹200/month and free trials are proposals. Confirm lawful merchant collection, invoicing and applicable taxes with an eligible adult/professional before real sales.

**Scheduling:** Do not implement now. First pilot is free without enforcement. Add this at the pre-commercial stage after core functionality, auth, reports, installer and pilot reliability are ready.
