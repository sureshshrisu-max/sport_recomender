# Progress

## Current phase
Phases 0–1 are in progress, not complete. The user authorized continuing without phase-by-phase approval through Phase 6, but the project still lacks required inputs and verification. Phases 2–6 have not been implemented.

## Done
- Added a FastAPI health route, PostgreSQL Compose service, backend image, CI workflow, and initial directories.
- Added initial SQLAlchemy tables and an Alembic migration for the Phase 1 entities. This is a minimal starting schema, not a finished feedback or feature implementation.
- Ruff and two tests ran locally; the fresh SQLite migration test round-trips each table. The health endpoint was run outside Docker in the previous turn.
- Generated PostgreSQL migration SQL offline; this does not prove it applies to PostgreSQL.
- Saved the supplied coolness v0 specification in `docs/coolness-v0.md`.

## Next
- Verify Compose and the migration/round-trip against a fresh PostgreSQL database, validate CI, and complete the phase checks.
- Confirm a provider and obtain access to a key for live ingestion verification. Do not put keys in chat or Git.
- Implement the supplied `docs/coolness-v0.md` after clarifying the unspecified promoted-team prior and resolving provider access.

## Known issues
- Docker and Compose are unavailable; no PostgreSQL or Compose verification has been performed. CI has not been validated or run on GitHub.
- The provider, ingestion, scoring, match API, runnable frontend, and validation notebook do not exist yet. A score or feature schema cannot be finalized without the user's specification.
- Two third-party deprecation warnings appear in tests. External network access is restricted; the live provider API may not be reachable from this environment.
