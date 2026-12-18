# Progress

## Current phase
Phases 0–6 are incomplete. Provider ingestion, scoring, API, frontend, and validation have partial implementations, but the end-to-end loop is not complete.

## Done
- Added a FastAPI health route, PostgreSQL Compose service, backend image, CI workflow, and initial directories.
- Added initial SQLAlchemy tables and an Alembic migration for the Phase 1 entities. This is a minimal starting schema, not a finished feedback or feature implementation.
- The fresh SQLite migration test round-trips each table; the health endpoint runs locally outside Docker.
- Added a Next.js/Tailwind discover/detail UI and basic component tests; typecheck, two frontend tests, and production build ran successfully. The UI uses a relative API proxy; onboarding and authentication remain missing.
- Added feedback score snapshots and a correlation notebook; the notebook executed with an empty synthetic SQLite database and reported insufficient data for every feature.
- Added a manual GitHub Actions live-ingestion workflow and one-shot refresh command; YAML parsed locally but the workflow has not run on GitHub.
- Generated PostgreSQL migration SQL offline; this does not prove it applies to PostgreSQL.
- Added and tested symmetric rivalry lookup; the curated list remains empty pending sources.
- Added a callable scoring service that reads stored standings and completed results, persists feature values, and marks missing inputs unscored; tested only with synthetic records. Prior-season data is not implemented.
- Added initial transactional provider-response ingestion and raw response storage, tested only with synthetic responses. An opt-in hourly scheduler now refreshes and rescores within one transaction, tested with synthetic responses only.
- Added feedback and ranked/detail match endpoints plus score storage columns and migrations, tested with synthetic SQLite fixtures. It is unauthenticated and not suitable for exposure to untrusted users; rating-time feature snapshots are stored when complete score data is available.
- Saved the supplied coolness v0 specification in `docs/coolness-v0.md`.
- Added configurable untuned weights, a guessed promoted prior, an empty rivalry list, and a standalone scoring calculation with fixture tests. Thirty-three backend tests and Ruff pass locally. Added a minimal provider client tested with synthetic mocked responses and partial reason rendering that suppresses claims it cannot verify.
- Added `stake_reach` (1.5, untuned) to limit distant zones in the stakes feature, clearer inside/outside wording in the stakes reason, a unique feedback constraint per user and match (migration 0007, 409 on repeat), and a shared per-refresh scoring context. All tested with synthetic fixtures only; the query reduction (181 to 85 on a 20-match fixture) has not been measured on real data, and migration 0007 has only run on SQLite.

## Next
- Verify Compose and the migration/round-trip against a fresh PostgreSQL database, validate CI, and complete the phase checks.
- Harden and verify the ingestion path with live provider data and a key. Add shared rate limiting, cache retention, and multi-process coordination; verify the optional scheduler against real data. Do not put keys in chat or Git.
- Complete the supplied `docs/coolness-v0.md`: reason generation, match storage and unscored persistence, ingestion integration, and remaining tests. Then complete API, onboarding, UI validation, and real-data analysis.

## Known issues
- The stakes feature may still be uninformative early in the season; `stake_reach` is a guess to revisit with real ratings. Cache retention is still unbounded. There is no way to create a user through the API, and the frontend does not yet submit feedback.
- Docker and Compose are unavailable; no PostgreSQL or Compose verification has been performed. CI has not been validated or run on GitHub.
- Live provider and scheduler verification, previous-season priors, complete reasons, onboarding, authentication, real-data validation, and historical backtest remain outstanding. The UI loads, but its match request returned HTTP 500 locally without DATABASE_URL. The ranked match endpoints have only been tested with synthetic SQLite fixtures. The supplied specification still needs to be implemented and verified end to end.
- Two third-party deprecation warnings appear in tests. External network access is restricted; the live provider API may not be reachable from this environment.

See [TASKS.md](../TASKS.md) for the phase-by-phase remaining work.
