# FanForge

FanForge helps a newcomer pick a Premier League match worth watching. It ranks upcoming matches with a transparent,
rule-based "coolness" score, says why in plain sentences, and moves matches involving clubs you follow up your own list.

It is a working prototype. Live ingestion and scoring have been checked, but the weights are untuned guesses
and it is not deployed.

## How it fits together

```mermaid
flowchart LR
  P[football-data.org] -->|hourly| J[jobs: ingest and score]
  J --> D[(PostgreSQL)]
  C[config/*.yaml] --> J
  C --> A
  D <--> A[FastAPI]
  A <-->|/api proxy| W[Next.js]
  W <--> U[Browser]
```

## Run with Docker Compose

```sh
cp .env.example .env    # change the password in POSTGRES_PASSWORD and DATABASE_URL
docker compose up --build
```

Open `http://localhost:3000`. The API is at `http://localhost:8000` with docs at `/docs`. Migrations run automatically.

The app starts empty. To load data, put a football-data.org key in `.env` as `FOOTBALL_DATA_API_KEY` and run
`docker compose --profile jobs up --build`. Never commit the key.

## Run without Docker

Python 3.11, Node.js 22 and a PostgreSQL database. In a virtual environment:

```sh
pip install -r backend/requirements-dev.txt
cd backend
export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/fanforge
alembic upgrade head
uvicorn app.main:app --port 8000
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

`python -m app.jobs --once` (from `backend/`, with the key set) performs one data refresh.

## Test

```sh
cd backend && ruff check . && pytest
cd frontend && npm run typecheck && npm test && npm run build
```

`tests/test_postgres.py` runs only when `TEST_DATABASE_URL` points at a throwaway PostgreSQL database; it migrates
that database up and then down to empty.

## API

| Route | Token | Purpose |
|---|---|---|
| `POST /users` | no | Create an anonymous account; returns the token once |
| `GET /teams` | no | Clubs seen in ingested data |
| `GET /me/clubs`, `PUT /me/clubs` | yes | Read or replace followed clubs |
| `GET /matches/upcoming` | optional | Scored matches; personal ranking when a token is sent |
| `GET /matches/{id}` | optional | One match with its feature breakdown |
| `POST /feedback` | yes | Rate a match, once per account |

## How scoring works

See [the specification](docs/coolness-v0.md). Weights are in `config/coolness_weights.yaml`, follow boosts in
`config/personalization.yaml`, and derbies (each with a source) in `config/rivalries.yaml`. While a team has played
fewer than 5 games the job also reads the previous season's table; a team missing from it is treated as promoted and
gets a guessed prior. A team that has not played yet is scored entirely from that prior (previous-season goals rate,
or the previous league average for a promoted team), flagged in `used_default`. If the provider refuses that request,
those matches stay unscored with a reason. For a production-shaped deployment (loopback ports, healthcheck, HTTPS
proxy notes), see [the deployment guide](docs/DEPLOYMENT.md).

## Limitations

- The live check covers ingestion and scoring in a throwaway database. The web pages have not been used with live data.
- Scores and boosts are untuned. There are no real ratings yet, so nothing is validated.
- Accounts are a token kept in the browser: no login or recovery. `POST /users` and `POST /feedback` are rate limited
  per process (per IP and per account); do not scale the backend out without moving that limiting to a shared store or
  the reverse proxy.
- Run only one jobs process; there is no distributed lock.
- Stakes ignore goal difference and do not detect mathematically decided races.
- Football data must be shown with "Football data provided by the Football-Data.org API". See [decisions](docs/DECISIONS.md) for terms.
