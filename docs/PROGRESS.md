# Progress

## Current state

The loop works end to end on synthetic data: ingest, score, rank, follow clubs, see why a match moved up, rate it.
It has not been run on live data and is not deployed.

## Built

- Ingestion with raw response cache (last 24 refreshes kept), hourly job, atomic refresh and rescoring.
- Coolness v0 with previous-season priors, promoted-team handling, sourced derbies and why-watch text.
  "Both teams" sentences appear only when each team passes the threshold on its own.
- Anonymous token accounts, club relationships, personal ranking, one rating per account and match with a score snapshot.
- Next.js pages: ranked matches, match detail with rating, and club selection.
- Docker Compose with migrations, backend, frontend and an optional jobs service.

## How it was checked

- Backend tests and Ruff, frontend typecheck, tests and production build: run locally.
- PostgreSQL migration and full-loop test, and a Compose start-up check: run by CI. See the latest CI run for results.
- Provider behaviour is tested only with synthetic responses.

## Remaining

See [TASKS.md](../TASKS.md).
