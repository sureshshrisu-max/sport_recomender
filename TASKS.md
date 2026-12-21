# FanForge tasks

What is left needs accounts, a key, or real users. Everything else from the earlier phase list is implemented;
see [progress](docs/PROGRESS.md) for how each part was checked.

## Provider

- [x] Live ingestion, derby team names and previous-season access checked (2026-12-21).
- [ ] Check the provider's current terms for the planned use and data retention.
- [ ] Use the web pages against live data.

## Needs a hosting account

- [ ] Choose a host and deploy. Add HTTPS and rate limiting (especially `POST /users`) first.
- [ ] Add screenshots from the live app.

## Needs real ratings

- [ ] Run `notebooks/feedback_correlations.ipynb` and report the results, including poor ones.
- [ ] Tune weights, `stake_reach`, the promoted prior and the follow boosts.
- [ ] Backtest against past seasons if the data source and its terms allow.

## Not planned for this version

- shadcn/ui, password or social login, discovery rating, distributed job locking.
