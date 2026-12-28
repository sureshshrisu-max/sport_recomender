# Deploying FanForge

This prepares a single-host deployment with Docker Compose, HTTPS terminated
by a reverse proxy on the host, and the application's own rate limiting
turned on. It has **not** been run against a real host yet: there is no
hosting account in this project, and nothing here should be read as a
verified deployment. The Compose files are checked by CI (`docker compose
config` for both files, plus a start-up check for the base file).

## Shape

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| P[Reverse proxy on host]
  P -->|127.0.0.1:3000| W[Next.js frontend]
  W -->|/api rewrite| A[FastAPI backend]
  A --> D[(PostgreSQL)]
  J[jobs service] --> A
  J --> D
```

Only the proxy is public. In production the frontend and backend ports bind
to loopback (`docker-compose.prod.yml`), the database port is never
published, and the browser only ever talks to the frontend origin — API calls
go through the Next.js `/api` rewrite to the backend container.

## Before you start

- A host running Docker with Compose v2.24 or newer (the production override
  uses `!override` port syntax), and a DNS name pointing at it for HTTPS.
- A football-data.org API key, kept only in the server's `.env`. Check the
  provider's current terms for your use and data retention first; the footer
  attribution must stay visible.
- Strong secrets. Replace every `change-me` in `.env` (passwords must also
  match inside `DATABASE_URL`, URL-encoded). Generate them, for example with
  `openssl rand -hex 32`. Never commit `.env`.

## Configure

```sh
cp .env.example .env   # then edit: POSTGRES_PASSWORD, DATABASE_URL, FOOTBALL_DATA_API_KEY
```

Rate-limit settings (requests per minute, per process) live in the same file:

| Variable | Default | Keys on |
|---|---|---|
| `FANFORGE_USER_RATE_LIMIT` | 20 | Client IP for `POST /users` |
| `FANFORGE_FEEDBACK_RATE_LIMIT` | 60 | Account for `POST /feedback` |

`FANFORGE_TRUST_PROXY=true` is set by the production override so the sign-up
limiter uses `X-Forwarded-For`. Only keep it enabled when the proxy directly
in front **overwrites** that header; otherwise clients could spoof their key.
Feedback is keyed by account, so it is unaffected either way. Note the pages'
API calls pass through the Next.js rewrite, so if that hop does not forward
the original client address, all sign-ups share one budget of
`FANFORGE_USER_RATE_LIMIT` per minute — raise it deliberately, and keep an
edge limit at the proxy as well.

## Start

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps   # backend should become healthy
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile jobs run --rm jobs python -m app.jobs --once
```

The first command also runs migrations (`migrate` service) before the backend
starts. The last command performs one data refresh and scoring pass; without
a provider key the app simply starts empty. To keep data fresh, run the jobs
service hourly:

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile jobs up -d
```

Run **one** jobs process only: there is no distributed lock, and the app's
rate limiter is per-process memory, so run **one** backend process (the image
runs a single uvicorn worker) or enforce shared limits at the proxy.

## HTTPS reverse proxy

Put this proxy in front before exposing the app. Any proxy that terminates
TLS and forwards to `127.0.0.1:3000` works; for example Caddy:

```caddyfile
fanforge.example.com {
    encode gzip
    reverse_proxy 127.0.0.1:3000
}
```

or nginx:

```nginx
server {
    listen 443 ssl;
    server_name fanforge.example.com;
    # ssl_certificate / ssl_certificate_key / TLS settings omitted
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Verify from outside the host:

```sh
curl -fsS https://fanforge.example.com/api/health   # {"status":"ok"} via the frontend rewrite
curl -fsS https://fanforge.example.com/              # the app, with scores after a refresh
```

(`/health` on the backend itself is reachable only on the host:
`curl http://127.0.0.1:8000/health`.)

## Operate

- Logs: `docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f backend jobs`
- Update: `git pull`, then the `up -d --build` command above. Migrations run
  automatically on the way up; there are no manual steps.
- Back up the database volume regularly, e.g.
  `docker compose exec db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql`
  using the values from `.env`.
- Roll back by checking out the previous release and re-running `up -d --build`.
- Rotate the provider key or database password in `.env` and recreate the
  affected services (`up -d --force-recreate`).

## Known limits of this setup

- One host, one backend process, one jobs process. No scaling without moving
  the rate limiter (and job scheduling) to shared infrastructure.
- `/health` does not check database connectivity.
- Scores and boosts are untuned guesses; there are no real user ratings yet.
  Deploying does not validate them.
- Screenshots for the README still need to be taken from the live app.
