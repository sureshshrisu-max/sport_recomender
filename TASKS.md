# FanForge tasks

What is left needs accounts, a key, or real users. Everything else from the earlier phase list is implemented;
see [progress](docs/PROGRESS.md) for how each part was checked.

## Needs a football-data.org key

- [ ] Add `FOOTBALL_DATA_API_KEY` as a repository Actions secret and run the `live-ingestion-check` workflow.
- [ ] Confirm the team names in `config/rivalries.yaml` match the provider's.
- [ ] Confirm the free tier allows the previous-season standings request.
- [ ] Check the provider's current terms for the planned use and data retention.

## Needs a hosting account

- [ ] Choose a host and deploy. Add HTTPS and rate limiting (especially `POST /users`) first.
- [ ] Add screenshots from the live app.

## Needs real ratings

- [ ] Run `notebooks/feedback_correlations.ipynb` and report the results, including poor ones.
- [ ] Tune weights, `stake_reach`, the promoted prior and the follow boosts.
- [ ] Backtest against past seasons if the data source and its terms allow.

## Not planned for this version

- shadcn/ui, password or social login, discovery rating, distributed job locking.
