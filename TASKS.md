# FanForge tasks

## Status

**The project is not complete.** The repository contains an early backend skeleton, an initial database schema, and part of a standalone scoring engine. There is no usable end-to-end match discovery application yet. All nine implementation phases (0–8) still have unfinished work; no reliable percentage or completion date can be calculated from the current information.

The most recent local checks reported **29 backend tests passed with 2 warnings**, **2 frontend tests passed**, a successful frontend build and typecheck, and the health endpoint returned `{"status":"ok"}` outside Docker. These results do not verify Docker, PostgreSQL, live data, or the full application.

## Phase 0 — Skeleton: started, verification outstanding

- [x] Add project directories, PostgreSQL Compose configuration, environment example, backend image, and FastAPI health endpoint.
- [x] Add a backend lint/test GitHub Actions workflow.
- [x] Run the health endpoint locally outside Docker and run backend tests and lint.
- [ ] Run `docker compose up --build` and verify the health endpoint through Compose.
- [ ] Validate and run the CI workflow; add frontend checks when the frontend exists.

## Phase 1 — Database: started, PostgreSQL verification outstanding

- [x] Add initial SQLAlchemy entities, relation enum, and Alembic migration.
- [x] Apply the migration and round-trip each table in a fresh SQLite test; generate PostgreSQL SQL offline.
- [ ] Apply the migration to a fresh PostgreSQL database and run a row round-trip for each table against it.
- [ ] Extend the minimal schema and migrations as required for ingestion, scoring, feedback, and validation.

## Phase 2 — Provider and ingestion: started

- [x] Select football-data.org's free tier as the intended provider and record the published limits and relevant terms in `docs/DECISIONS.md`.
- [x] Add a basic provider interface and client for documented competition endpoints, tested with synthetic mocked responses.
- [ ] Verify the client and refresh against real provider data; harden error handling, response validation, and refresh/rate-limit behavior.
- [x] Add initial raw response storage and transactional ingestion, tested with synthetic fixtures.
- [x] Add an opt-in hourly APScheduler job that invalidates old scores and recomputes within the same transaction; test rollback with synthetic data.
- [ ] Verify the job with live data, and add cache retention/reuse, robust rate-limit handling, and distributed coordination before running multiple workers.
- [ ] Add representative saved provider response fixtures once access and terms permit; current unit tests use explicitly synthetic mocked responses and no live calls.
- [x] Add a manually dispatched GitHub Actions ingestion check using an ephemeral PostgreSQL service and repository secret; locally parse its YAML.
- [ ] Configure the repository secret and run the workflow on GitHub to verify real fixtures and standings. The workflow has not yet been run, and provider API access is restricted in this sandbox.
- [ ] Verify current terms and access to prior-season data before relying on it; do not assume availability or reuse rights.

## Phase 3 — Coolness engine: partially implemented

- [x] Save the supplied specification, configurable weights, guessed promoted-team prior, empty rivalry list, and initial standalone calculations.
- [x] Test the composite example, worked stakes example, early-season handling, and a symmetry/range example with fixtures.
- [ ] Complete and audit the calculation against every requirement and edge case in `docs/coolness-v0.md`, including missing data and defaults.
- [x] Keep the rivalry list empty until classifications are sourced; implement and test symmetric lookup.
- [ ] Add sourced entries if wanted and verify loading through an automated scoring job.
- [ ] Complete why-watch text: initial top-two/threshold logic suppresses templates whose claims cannot yet be verified from individual team data.
- [x] Add nullable columns for features, default flags, scores, sub-ratings, stake metadata, weights version, and snapshot reference.
- [x] Add a callable scoring service that writes feature values or an unscored reason from stored fixture data; test it with synthetic SQLite records.
- [x] Connect scoring to the opt-in refresh job with atomic rollback tests.
- [ ] Validate automatic scoring against real data and redesign the row-per-team snapshot as a complete shared standings snapshot.
- [ ] Complete scoring integration, previous-season priors, sourced rivalry data and remaining specification tests; the scheduler has not been verified with a real provider.

## Phase 4 — API: started

- [x] Add an initial locally tested feedback endpoint with rating validation and a migration.
- [x] Add ranked upcoming matches and match detail endpoints with feature breakdowns, exercised with synthetic SQLite fixtures.
- [ ] Integrate real scored data and add authentication before exposing feedback to untrusted users.
- [ ] Verify all routes against real ingested data on PostgreSQL. API tests so far use SQLite fixtures; discovery rating is omitted.

## Phase 5 — Frontend: started

- [x] Build initial Next.js/Tailwind discover and detail pages with a rating form requiring an existing user ID.
- [ ] Implement onboarding, shadcn/ui integration, and a safe authenticated rating flow.
- [ ] Show a truthful reason where one exists; avoid placeholder controls and misleading data.
- [x] Add basic discover component tests; run frontend typecheck and build.
- [ ] Verify frontend pages and a submitted rating end to end against PostgreSQL and real data.

## Phase 6 — Feedback and validation: started

- [x] Save a score and feature snapshot with feedback when a complete score exists; missing scores are recorded as null. Tested with synthetic data.
- [ ] Verify rating-time snapshots against real data and PostgreSQL.
- [x] Build the correlation notebook and execute it against an empty synthetic SQLite database; it reports insufficient data.
- [ ] Run the notebook against real collected feedback and report results and limitations honestly.
- [ ] Backtest against observable excitement only if the selected data source and its terms support the necessary historical data.

## Phase 7 — Club attachment and relationships: not implemented

- [ ] Add the specified club relationship data and user-selected attachment behavior.
- [ ] Test that following a club changes ranking and explains why, without assuming secondary loyalties.

## Phase 8 — Polish and deploy: not implemented

- [ ] Choose a suitable free-tier deployment and verify a live URL.
- [ ] Add screenshots or a demo, an architecture diagram, limitations, and outstanding issues.
- [ ] Verify a fresh clone can be set up using the README alone.

## Current blockers and cautions

- Docker/Compose are not installed in the current environment, so Compose and PostgreSQL have not been verified here.
- Live provider verification needs an API key supplied securely, plus network access to the provider; never put keys in chat or Git.
- The free provider's available history, licensing, and terms must be checked for the planned uses. The scoring weights and promoted-team prior are untuned guesses, not measured facts.
- No match data, ratings, or validation results should be presented as real until actually collected and verified.
