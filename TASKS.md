# FanForge tasks

The main loop is implemented; see [progress](docs/PROGRESS.md) for how each part was checked. What is left is
below: some code work, then things that need a hosting account or real users.

## Code

- [x] Rate limit `POST /users` and `POST /feedback`. (Per-minute, per-process; sign-ups by IP, feedback by account. See `docs/DEPLOYMENT.md` for the single-process caveat.)
- [x] Handle provider rate limits (429) and temporary errors with a bounded retry, and validate response shapes.
- [x] Score matches where a team has not played yet, using the previous season as the specification says. (Goals fallback documented in section 6 of the specification.)
- [x] Audit the code and tests against sections 6, 7 and 10 of the [specification](docs/coolness-v0.md). See [the audit](docs/spec-audit.md).
- [x] Add saved synthetic provider response fixtures. (`backend/tests/fixtures/football_data/`)
- [x] Prepare deployment configuration and a short deployment guide. (`docker-compose.prod.yml`, [deployment guide](docs/DEPLOYMENT.md); not yet run on a real host.)

## Provider

- [x] Live ingestion, derby team names and previous-season access checked (2026-12-21).
- [ ] Check the provider's current terms for the planned use and data retention.
- [ ] Use the web pages against live data.

## Needs a hosting account

- [ ] Choose a host and deploy. Add HTTPS and the rate limiting above first.
- [ ] Add screenshots from the live app.

## Needs real ratings

- [ ] Run `notebooks/feedback_correlations.ipynb` and report the results, including poor ones.
- [ ] Tune weights, `stake_reach`, the promoted prior and the follow boosts.
- [ ] Backtest against past seasons if the data source and its terms allow.

## Not planned for this version

- shadcn/ui, password or social login, discovery rating, distributed job locking.
