# Progress

## Current state

The loop works end to end on synthetic data: ingest, score, rank, follow clubs, see why a match moved up, rate it.
On 2026-12-21 the live check ingested 20 teams and 380 matches, scored all 221 upcoming ones, matched every derby name and was allowed the 2025 standings.
It is not deployed.

## Built

- Ingestion with raw response cache (last 24 refreshes kept), hourly job, atomic refresh and rescoring.
- Coolness v0 with previous-season priors, promoted-team handling, sourced derbies and why-watch text.
  "Both teams" sentences appear only when each team passes the threshold on its own.
- Anonymous token accounts, club relationships, personal ranking, one rating per account and match with a score snapshot.
- Next.js pages: ranked matches, match detail with rating, and club selection.
- Docker Compose with migrations, backend, frontend and an optional jobs service.
- Per-process rate limiting on `POST /users` (by IP) and `POST /feedback` (by account), returning 429 with `Retry-After`.
- Provider client with bounded retry on 429/5xx/transport errors and response-shape validation before anything is stored.
- Matches involving a team that has not played yet are scored from the previous season (goals included), flagged as defaults.
- Saved synthetic provider fixtures under `backend/tests/fixtures/football_data/`, used by provider, ingestion and scoring tests.
- Production Compose override (`docker-compose.prod.yml`) and a deployment guide (`docs/DEPLOYMENT.md`); not yet run on a real host.

## How it was checked

- Backend tests and Ruff, frontend typecheck, tests and production build: run locally.
- PostgreSQL migration and full-loop test, and a Compose start-up check: run by CI. See the latest CI run for results.
- Live provider: the manual `live-ingestion-check` workflow. Automated tests use synthetic responses.

## Remaining

See [TASKS.md](../TASKS.md).
