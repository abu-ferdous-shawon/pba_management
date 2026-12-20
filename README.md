# PBA Club Manager

Billiard club management for Pro Billiard Academy, Dhaka: live table board, session timing,
automatic billing and splitting, dues, expenses, daily closing, dashboard and reports.

> Status: **Phase 0 complete** (foundation + auth). See `docs/PROGRESS.md`.
> Full setup guide arrives with Phase 6.

## Quick start (development)

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16, Redis 7.

```bash
# backend
cd backend
uv sync
export PBA_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/pba_dev
export PBA_REDIS_URL=redis://127.0.0.1:6379/0
uv run alembic upgrade head
PBA_BOOTSTRAP_OWNER_USERNAME=owner PBA_BOOTSTRAP_OWNER_PASSWORD='choose-a-strong-one' \
  uv run python -m app.cli bootstrap-owner
uv run uvicorn app.main:get_app --factory --reload

# frontend (new terminal)
cd frontend && npm ci && npm run dev      # http://localhost:5173
```

## Checks

```bash
cd backend && uv run ruff check . && uv run mypy && uv run pytest   # needs PBA_TEST_* env, see docs
cd frontend && npm run lint && npm run typecheck && npm test
```

## Production (Docker)

```bash
cp .env.example .env     # fill in secrets
docker compose up -d --build
```
# pba_management
