# Progress

Honesty rule: "Verified" means the command was actually run and its result observed in the authoring
sandbox. "Written, not run" means the file exists but could not be executed there.

## Phase 0 - Foundation

### Built
* **Backend** (FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2): app factory, layered
  api -> services -> repositories -> models, consistent error format, request ids, JSON logging,
  security headers, `/health/live` + `/health/ready`, OpenAPI docs in dev only.
* **Auth**: argon2id, server-side sessions (hash-only storage), idle + absolute expiry,
  CSRF + Origin guard, lockout with exponential backoff, logout / logout-everywhere,
  change password (other devices signed out).
* **RBAC**: Owner / Manager / Cashier permission matrix, enforced by a dependency on every route.
* **Users** (owner only): create, list, update (optimistic `version`), reset password, deactivate
  (ends sessions), self-demotion and last-owner protection.
* **Audit log**: append-only, DB trigger blocks UPDATE/DELETE/TRUNCATE; owner view endpoint.
* **Migration** `0001` (users, auth_sessions, audit_log + trigger) with downgrade.
* **Frontend** (React 19, TS strict, Vite, Tailwind 4, TanStack Query, React Router, i18next):
  login, protected routes, app shell (EN/বাংলা switch, dark mode, offline banner, sign-out),
  API client with CSRF + typed errors, BDT/Asia-Dhaka formatting.
* **Infra files**: backend Dockerfile (non-root, multi-stage), gunicorn config, docker-compose.yml
  (nginx, api x2, postgres, redis, migrate job), nginx config (LB, gzip, headers, limits, SSE, TLS),
  `.env.example`, GitHub Actions CI, pre-commit config.

### Verified (run in the sandbox)
| Check | Result |
|-------|--------|
| Backend tests (real PostgreSQL 16 + Redis 7) | **116 passed** (warnings treated as errors) |
| Backend coverage | **87.4 %** total (gate 80 %) |
| ruff check / ruff format --check | clean |
| mypy --strict (34 files) | clean |
| bandit | no findings (one intentional dev placeholder annotated) |
| pip-audit | no known vulnerabilities |
| Alembic upgrade -> downgrade -> upgrade, `alembic check` | clean, no drift |
| Audit trigger (manual SQL) | UPDATE / DELETE / TRUNCATE rejected |
| Frontend tests (Vitest + RTL + axe) | **35 passed** |
| eslint / tsc / prettier / `npm run build` | clean; `npm audit` 0 vulnerabilities |
| `docker compose config` | valid |
| `nginx -t` (nginx 1.24, `http2 on` line removed; production image is 1.27) | syntax ok |
| Real server smoke test (gunicorn + 2 uvicorn workers, curl) | health, login, CSRF 403 -> 204, 401 after logout, JSON logs: all as expected |

### Written, not run (no Docker daemon / no GitHub in the sandbox)
* `docker compose up` / image builds -> first real run will be on your machine or in CI.
* GitHub Actions workflow, trivy, gitleaks, pre-commit hook execution.
* TLS entrypoint script was run standalone (generates a self-signed cert) but not inside the image.

### Known gaps carried to later phases
* TOTP 2FA, Redis rate limiting, uniform login throttle (A9) -> Phase 5.
* First-run onboarding screens (tables, tariff, users) -> need Phase 1-2 endpoints.
* User-management screen for owners (API exists, no UI yet).
