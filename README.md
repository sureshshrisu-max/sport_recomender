# FanForge

FanForge is a planned football discovery platform for newcomers, starting with Premier League matches and transparent reasons to watch. Several phases are in progress; the backend health, feedback, and initial ranked-match endpoints and database schema exist. See [progress](docs/PROGRESS.md) and [decisions](docs/DECISIONS.md).

## Run with Docker Compose

Requires Docker with the Compose plugin. Copy `.env.example` to `.env` and replace the example database password in both `POSTGRES_PASSWORD` and `DATABASE_URL` (URL-encode special characters), then run:

```sh
cp .env.example .env
docker compose up --build
```

In another terminal, run `curl http://localhost:8000/health`; the expected response is `{"status":"ok"}`. Stop with Ctrl+C and `docker compose down`. The PostgreSQL volume persists unless explicitly removed. After startup, apply migrations with `docker compose exec backend alembic upgrade head` before using database endpoints. This Compose setup has **not been verified**, because Docker is unavailable in the current environment.

## Run the backend without Docker

Requires Python 3.11 and pip:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Check `curl http://localhost:8000/health`. The endpoint reports process health only, not PostgreSQL connectivity.

## Lint and test

From the repository root, with the virtual environment installed and activated:

```sh
cd backend
ruff check .
pytest -q
```

## Limitations

- Compose and the CI workflow have not been validated. The frontend is an early local-only version; onboarding and authentication are missing.
- No verified real match data or live-validated automated scoring exists yet; ranked-match routes have only been tested with fixtures.
- football-data.org is the selected provider, but live access and applicable terms for planned uses remain to be verified.

## Database migration (initial, unverified on PostgreSQL)

Set `DATABASE_URL` in your shell to a SQLAlchemy PostgreSQL URL using the `postgresql+psycopg` driver, then from `backend/` run `alembic upgrade head`. Do not commit credentials. The initial migration has been exercised only against SQLite; its PostgreSQL SQL was generated offline, not applied. The schema is incomplete for later phases.

## Coolness (work in progress)

The standalone calculations in `backend/app/coolness.py` use untuned rule-based weights, not machine learning. A callable scoring service can store results used by the API, but it is not automatic or backed by verified real match data yet. The promoted-team prior of 1.0 PPG is a guess, and the rivalry list is empty. Stakes use an untuned `stake_reach` of 1.5 points per remaining game (3.0 gives the original spec behaviour), ignore goal-difference tiebreaks and do not detect mathematically decided races beyond the documented gap condition. See [the specification](docs/coolness-v0.md).

## Provider client (work in progress)

A minimal football-data.org client and a manual transactional ingestion function exist, but have not been verified against live data. Their tests use synthetic mocked responses, not real provider data. An opt-in scheduler refreshes and recomputes scores in one transaction, but it has only been tested with synthetic data. Cache retention, shared rate limiting, and distributed coordination are not implemented. Set `FOOTBALL_DATA_API_KEY` locally when integration is implemented; never commit a real key. The provider requires visible attribution when its data is displayed: “Football data provided by the Football-Data.org API”. See [decisions](docs/DECISIONS.md) for terms and limitations.

## Feedback API (local development only)

After configuring `DATABASE_URL` and applying migrations, `POST /feedback` accepts `match_id`, `user_id`, `watched`, and an optional integer `rating` from 1 to 5. A rating requires `watched: true`; the referenced user and match must already exist, and a user can submit feedback for a match only once (a repeat returns 409). The route currently has **no authentication**, trusts the supplied user ID, and must not be exposed to untrusted users. When a complete stored score is available, feedback saves a snapshot of its features, score, version, and default flags; otherwise the snapshot is null. No real-data end-to-end verification has been performed. Interactive OpenAPI documentation is available at `/docs`.

## Match API (work in progress)

`GET /matches/upcoming` returns upcoming matches with complete stored score records, highest score first. `GET /matches/{id}` returns match details or indicates that a score is unavailable. These routes require `DATABASE_URL` and migrations; the optional scheduler can invoke the scoring service, but neither has been verified against real data. They have been tested only with synthetic SQLite fixtures, not live provider data or PostgreSQL.

The experimental scoring service reads a stored standings refresh and matching season response, and writes a score or an explicit missing-data reason. It may be invoked by the optional scheduler. Previous-season PPG is not yet stored, so it leaves early-season matches unscored; the caller must pass the curated rivalry list, which is currently empty.

## Feedback validation (work in progress)

`notebooks/feedback_correlations.ipynb` reads qualifying feedback snapshots from a migrated database specified by `DATABASE_URL`. Install `notebooks/requirements.txt` in addition to the backend requirements and run it with a Jupyter-compatible notebook environment. It excludes missing snapshots and defaulted features and reports sample sizes. It was executed against an empty synthetic SQLite database and reported insufficient data for every feature; **no real-world validation results are available**. Correlations do not establish causation. A historical backtest has not been implemented.

## Frontend (work in progress)

With Node.js 22 and the backend running:

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. The browser uses relative `/api` URLs; the Next server proxies to `BACKEND_INTERNAL_URL` (default `http://127.0.0.1:8000`). Set that variable to the backend address reachable from the Next server if running separately. Run `npm run typecheck`, `npm test`, and `npm run build` from `frontend/`. The detail-page rating form requires an existing user ID. There is no authentication or onboarding; do not expose the feedback endpoint to untrusted users. No real-data end-to-end flow has been verified.

## Optional data refresh job (experimental)

After migrating a database and installing backend requirements, set `DATABASE_URL` and `FOOTBALL_DATA_API_KEY` securely in the environment and run `python -m app.jobs` from `backend/`. Do not paste the key into chat or commit it. The job runs immediately and hourly thereafter, making three provider requests per refresh. Run **only one scheduler process**; no distributed lock or shared rate limiter exists. Transactions roll back on refresh or scoring errors, and incomplete matches remain unscored. Live provider access has not been verified; the current sandbox's network restrictions may prevent it even with a key. Raw response retention is not yet bounded.

## Manual live ingestion check

`.github/workflows/live-ingestion.yml` is a manually dispatched GitHub Actions workflow. It starts an ephemeral PostgreSQL service, applies migrations, runs `python -m app.jobs --once`, and checks that team, standings, and match counts are nonzero without printing provider payloads. Add `FOOTBALL_DATA_API_KEY` as a **repository Actions secret** in GitHub Settings; do not put the key in chat or a tracked file. The workflow must be committed and available on the repository's default branch before it can be dispatched manually.

The workflow YAML has been parsed locally, but it has not been run on GitHub or verified with real data. A successful run demonstrates ingestion only; it does not prove scores are produced, validate the frontend, or establish data licensing. The ephemeral database is discarded when the job finishes.
