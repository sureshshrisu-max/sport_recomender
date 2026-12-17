# FanForge

FanForge is a planned football discovery platform for newcomers, starting with Premier League matches and transparent reasons to watch. Phases 0–1 are in progress; the backend health endpoint and an initial database schema exist. See [progress](docs/PROGRESS.md) and [decisions](docs/DECISIONS.md).

## Run with Docker Compose

Requires Docker with the Compose plugin. Copy `.env.example` to `.env` and replace the example database password, then run:

```sh
cp .env.example .env
docker compose up --build
```

In another terminal, run `curl http://localhost:8000/health`; the expected response is `{"status":"ok"}`. Stop with Ctrl+C and `docker compose down`. The PostgreSQL volume persists unless explicitly removed. This Compose setup has **not been verified**, because Docker is unavailable in the current environment.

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

- Compose and the CI workflow have not been validated; there is no runnable frontend yet.
- No match data, recommendations, database models, or football API exists yet.
- A data provider has not been selected; its availability and terms remain to be verified.

## Database migration (initial, unverified on PostgreSQL)

Set `DATABASE_URL` in your shell to a SQLAlchemy PostgreSQL URL using the `postgresql+psycopg` driver, then from `backend/` run `alembic upgrade head`. Do not commit credentials. The initial migration has been exercised only against SQLite; its PostgreSQL SQL was generated offline, not applied. The schema is incomplete for later phases.
