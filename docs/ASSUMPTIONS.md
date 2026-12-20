# Assumptions and decisions

Where the brief left something open, a configurable default was chosen. Each entry says what was
decided and why, so it can be changed deliberately. Items marked **REVIEW** need a human decision.

## Environment and tooling

| # | Decision | Reason |
|---|----------|--------|
| A1 | Backend pinned to **Python 3.12** (`requires-python = ">=3.12,<3.13"`). | Brief says 3.12; the authoring sandbox also has 3.13, so it is pinned explicitly. |
| A2 | **TypeScript 6.0.x**, not 7. | The current Vite template ships TS 7, but `typescript-eslint` only supports TS `<6.1`. ESLint is mandatory in the brief, so TS is pinned (no `--force`). Revisit when typescript-eslint supports 7. |
| A3 | **Tailwind CSS v4** with hand-written shadcn-style components (Radix Slot + class-variance-authority). | The shadcn CLI is interactive; the components are small and live in `src/components/ui`. |
| A4 | Integration tests use real PostgreSQL 16 + Redis 7 from `PBA_TEST_DATABASE_URL` / `PBA_TEST_REDIS_URL`; testcontainers is the fallback when those are unset. | The authoring sandbox has no Docker daemon but has native Postgres/Redis. CI uses service containers. Tests are skipped (never faked) if neither is available. |

## Security and auth

| # | Decision | Reason |
|---|----------|--------|
| A5 | Sessions are **opaque server-side tokens** (only the SHA-256 is stored), in an httpOnly, `SameSite=Lax` cookie. Not JWT. | Instant revocation (deactivate user, logout everywhere) without waiting for token expiry. |
| A6 | Session lifetime: idle **8 h**, absolute **24 h** (`PBA_SESSION_IDLE_MINUTES`, `PBA_SESSION_ABSOLUTE_MINUTES`). | A shift is ~8 h; a forgotten logged-in tablet must not stay open for days. |
| A7 | CSRF token = HMAC(secret, session token), returned in the JSON body and sent as `X-CSRF-Token`; plus an `Origin` allowlist. No CSRF cookie. | Stateless, bound to one session, unreadable cross-site. Enforced inside the auth dependency so a new route cannot forget it (a test sweeps every write route). |
| A8 | Login lockout: after **5** consecutive failures, lock for 30 s, doubling each further failure, capped at 15 min. Configurable. | Brief asks for lockout/exponential backoff. |
| A9 | **REVIEW** A locked account answers `429 login_locked` while unknown usernames answer `401`, which lets an attacker learn that a username exists. Accepted for now. | Phase 5 adds a Redis throttle keyed by IP + username that behaves identically for existing and unknown users. |
| A10 | Password policy: min **10** chars, not all digits, some variety, must not contain the username. | Length-first guidance (ASVS). Configurable via `PBA_PASSWORD_MIN_LENGTH`. |
| A11 | Audit log never stores passwords, hashes, tokens, TOTP secrets or **phone numbers**; entries reference customers by id. A DB trigger rejects UPDATE/DELETE/TRUNCATE. | Privacy requirement + append-only requirement. |
| A12 | An owner cannot demote/deactivate themselves, and the last active owner can never be removed. | Prevents locking the club out of its own system. |
| A13 | The API trusts `X-Real-IP` only when `PBA_TRUST_PROXY_HEADERS=true` (set in Compose where only nginx can reach the API). | Prevents spoofing client IPs in audit/rate limits. |

## Roles (permission matrix in `app/core/permissions.py`)

| # | Decision |
|---|----------|
| A14 | **Cashier**: check-in, sessions, billing, payments, due collection, *limited* discounts; masked phone numbers in lists. |
| A15 | **Manager**: everything operational plus any discount, expenses, **day closing**, dashboard, reports, full phone numbers, table setup. Cannot manage users/tariff, reopen a day, view the audit log or run privacy export/anonymise. |
| A16 | **Owner**: all permissions. Day closing is allowed for Manager *and* Owner (brief only reserves *reopening* for the Owner). |
| A17 | The limit for a Cashier's discount is a configurable tariff setting (built in Phase 2); default to be recorded there. |

## Data and money

| # | Decision | Reason |
|---|----------|--------|
| A18 | UUID primary keys everywhere (not sequential ids). | Not guessable, which reduces IDOR risk. A human-friendly receipt number is added in Phase 3. |
| A19 | Money is whole BDT (integers). UI formats as `৳4,172` (Bangla digits in Bangla mode) with **western** digit grouping. | Ledger convention is a ৳ prefix; amounts here rarely exceed 5 digits. Lakh/crore grouping can be added later. |
| A20 | All timestamps are UTC in the database; the UI renders `Asia/Dhaka`. | Brief. |

## UI

| # | Decision |
|---|----------|
| A21 | **REVIEW** Bangla translations were written by the assistant and need review by a native speaker before launch (`frontend/src/i18n/bn.json`). |
| A22 | Language and theme choices are stored in `localStorage` (wrapped in try/catch because storage can be blocked). |
| A23 | The home screen in Phase 0 is a welcome placeholder; the live table board replaces it in Phase 1. |

## Deployment

| # | Decision |
|---|----------|
| A24 | nginx runs as the unprivileged image on 8080/8443, published as 80/443. If no Let's Encrypt certificate exists, the entrypoint generates a **self-signed** one so a clean `docker compose up` starts (browsers will warn). |
| A25 | nginx balances over the `api` service name using an `upstream` group with passive health checks. Docker DNS is resolved when nginx starts, so after scaling or recreating API containers, restart nginx (`docker compose restart nginx`). Documented in the runbook. |
| A26 | The first Owner is created by the one-shot `migrate` job from `PBA_BOOTSTRAP_OWNER_USERNAME/PASSWORD` only when no users exist (idempotent). |

## Additions beyond the written spec (recorded as required)

* `python -m app.cli create-owner | bootstrap-owner` (needed for first-run on a clean machine).
* `HEAD` accepted on `/health/live` and `/health/ready` (load balancers often probe with HEAD).
* `GET /api/v1/audit` (owner-only audit-log view) so audit entries are verifiable without database access.
