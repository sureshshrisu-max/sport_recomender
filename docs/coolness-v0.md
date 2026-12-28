# Coolness v0

Status: draft. Rule-based. No machine learning. All weights are untuned guesses.

Coolness is a 0 to 100 score for how entertaining an upcoming match is likely to be. It is not a win probability and it is not a measure of popularity.

Any score produced by this model is an output of an untuned formula. It must never be presented as an evaluation of a match's quality. Example numbers in this document are test fixtures, not real matches.

## 1. Scope

- Football only. One competition at a time (first target: Premier League).
- Input: standings snapshot and match results available from the data provider.
- Output: per-match feature values, a coolness score, two sub-ratings, and why-watch text.
- Not in v0: discovery rating, personalized rating, player-level features, playing-style features, historical head-to-head context. These need data or user history that v0 does not have.

## 2. Formula

```
coolness = 100 * sum(weight_i * feature_i)
```

Every feature is normalized to the range 0 to 1. Weights sum to 1. Weights live in `config/coolness_weights.yaml` and are never hardcoded.

| Feature    | Weight | Measures                                                            |
|------------|--------|---------------------------------------------------------------------|
| stakes     | 0.25   | How much the result affects a title, European, or relegation race   |
| rivalry    | 0.15   | Hand-curated rivalry lookup                                         |
| attacking  | 0.15   | Goals scored plus conceded per game, both teams                     |
| closeness  | 0.15   | How evenly matched the teams are on points per game                 |
| form       | 0.10   | Combined points from each team's last 5 matches                     |
| quality    | 0.10   | Average strength of the two teams                                   |
| underdog   | 0.10   | Large table gap where the lower team is in decent form              |

Why these weights: stakes is highest because a match that matters tends to feel like it matters. The rest are close to equal because there is no data yet to rank them. This is a guess, and Phase 6 exists to test it.

## 3. Notation

For team T before the match:

- `played_T`: league matches played
- `points_T`, `rank_T`
- `ppg_T = points_T / played_T`
- `gf_pg_T`, `ga_pg_T`: goals scored and conceded per match
- `last5_T`: points from the last min(5, played_T) league matches
- `N`: number of teams in the league
- `total_games`: matches per team in a full season (38 for the Premier League, set in config)
- `games_remaining_T = total_games - played_T`

All inputs come from the database, populated from the provider. A feature that cannot be computed must be reported as missing, never silently set to a default (see section 6 for the documented exceptions).

## 4. Features

### 4.1 stakes

For each zone, find the points gap between the team and the line that defines the zone, then convert it to a stake value. Zones are configured as cutoff ranks `k`, meaning the line between rank k and rank k+1:

| Zone       | k  |
|------------|----|
| title      | 1  |
| top4       | 4  |
| europe     | 7  |
| relegation | 17 |

Gap for team T and cutoff k:

```
if rank_T <= k:  gap = points_T - points[rank k+1]
else:            gap = points[rank k] - points_T
```

A zone counts only if `gap <= reach_T`, where `reach_T = stake_reach * games_remaining_T`. Otherwise its stake is 0.

```
zone_stake = (1 - gap / (reach_T + 3)) * (0.5 + 0.5 * played_T / total_games)
team_stake = max(zone_stake over zones)
stakes     = 0.6 * max(team_stake_A, team_stake_B) + 0.4 * min(team_stake_A, team_stake_B)
```

`stake_reach` is the largest points swing per remaining game that still counts as being in contention, set in config. The original v0 value of 3.0 is the mathematical maximum, which lets almost every team count for almost every zone early in the season. The config now uses 1.5, an untuned guess; setting 3.0 restores the original behaviour. The second factor makes late-season matches count more than early ones. If `games_remaining_T = 0`, the team's stake is 0.

Known simplifications, to document in the README: goal difference tiebreaks are ignored, and the model does not check whether a zone is mathematically already decided beyond the gap condition.

Worked check (fixture, not real; `stake_reach` 3.0, the original formula): played 30, total 38, gap 3, games_remaining 8. Condition: 3 <= 24, so the zone counts. `zone_stake = (1 - 3/27) * (0.5 + 0.5 * 30/38) = about 0.795`.

### 4.2 rivalry

Lookup in `config/rivalries.yaml`:

- 0.0: no entry
- 0.5: notable or regional rivalry
- 1.0: major derby

The file is curated by hand. Each entry must have a comment naming where the classification came from. Rivalry is symmetric: (A, B) and (B, A) give the same value.

### 4.3 attacking

```
attacking = min(1, ((gf_pg_A + ga_pg_A + gf_pg_B + ga_pg_B) / 2) / goals_cap)
```

`goals_cap` is 4.0 and set in config. The inner term is the average goals per match in the two teams' games.

### 4.4 closeness

```
closeness = 1 - abs(ppg_A - ppg_B) / 3
```

3 is the maximum possible points per game.

### 4.5 form

```
form_T = last5_T / (3 * min(5, played_T))
form   = (form_A + form_B) / 2
```

### 4.6 quality

```
quality = mean(ppg_A, ppg_B) / max(ppg of all teams in the league)
```

### 4.7 underdog

```
rank_gap  = abs(rank_A - rank_B) / (N - 1)
lower     = the team with the worse (higher-numbered) rank
form_low  = last5_lower / (3 * min(5, played_lower))
underdog  = rank_gap * form_low
```

Values near 1 are rare by construction. That is acceptable for v0. If analysis later shows the feature is compressed, renormalize it then.

## 5. Sub-ratings

Both are on the 0 to 100 scale and use the v0 weights renormalized within the group.

```
entertainment = 100 * (0.15*attacking + 0.10*form + 0.10*quality + 0.15*closeness) / 0.50
story         = 100 * (0.25*stakes + 0.15*rivalry + 0.10*underdog) / 0.50
```

Discovery rating is not computed in v0. It depends on a user's history and exists only after onboarding and feedback are built. The API must omit the field rather than return a placeholder.

Universal and personalized ratings are separate. v0 only produces the universal one.

## 6. Early season and missing data

- If `played_T < 5`, blend current and prior points per game:
  `ppg_T = (played_T * ppg_current + (5 - played_T) * ppg_prior) / 5`
  where `ppg_prior` is the team's previous-season ppg. Source it from the provider's previous-season standings.
- Promoted teams have no previous top-flight ppg. Use `promoted_prior_ppg` from config. Its starting value is a guess and must be labeled as one.
- If `played_T = 0`, ppg comes entirely from the prior. For form, use the neutral value 0.5 and record that it was a default.
- Goals per game is undefined at `played_T = 0`; the original text did not cover this. The implemented rule (2026-12-28 audit) is: use the team's previous-season goals-for-plus-against per game, or, for a promoted team with no top-flight prior, the previous season's league-average goals per game. Record it as a default. With neither available, do not score the match. This only changes the `played_T = 0` case; teams that have played use their current-season rate as before.
- Any feature that used a default must set a `used_default` flag in the stored record so later analysis can exclude it.
- If the data needed for a feature is missing and no documented default applies, do not score the match. Mark it unscored with a reason.

## 7. Why-watch text

1. For each feature compute `contribution = weight * value`.
2. Take the two highest contributions.
3. Keep only those whose feature value is at least `reason_threshold` (config, default 0.6).
4. Render each with its template. If none qualify, show no reason text. Do not show a generic fallback.

Templates may only use values from the database. They must not invent claims.

```
stakes    -> "{team} are {gap} points from {zone_label}, so this result matters."
rivalry   -> "{rivalry_name}, one of the bigger fixtures in the league."
attacking -> "Both sides have been involved in a lot of goals this season."
closeness -> "The two teams are close on points per game."
form      -> "Both teams have taken a good number of points from their last matches."
quality   -> "Both teams are among the stronger sides in the league this season."
underdog  -> "{lower_team} are well below {higher_team} in the table but in decent form."
```

The stakes template needs the zone that produced the team's max stake, so the stakes calculation must return it.

## 8. Storage

For every scored match store, in `match_features`:

- match_id
- the 7 feature values
- `used_default` flag per feature, or one JSON field listing which features used defaults
- `weights_version` (for example `v0`)
- `coolness`, `entertainment`, `story`
- the zone and gap that produced each team's stake
- `computed_at` and `standings_snapshot_id`

Store feature values separately from the final score. This allows re-scoring old matches when weights change and lets Phase 6 correlate individual features with user ratings.

## 9. Configuration files

```
config/coolness_weights.yaml     # weights, weights_version, goals_cap, reason_threshold,
                                 # promoted_prior_ppg, stake_reach, zones, total_games
config/rivalries.yaml            # hand-curated, each entry sourced in a comment
```

## 10. Tests

Unit tests with fixed inputs and exact expected outputs, using a small tolerance for floats.

1. Weights in config sum to 1. The test fails if they do not.
2. Each feature function returns a value in [0, 1] for valid inputs, including edge cases (zero games remaining, equal teams, rank gap of 0).
3. Stakes: the worked check in 4.1 returns about 0.795.
4. Composite example (fixture): with stakes 0.8, rivalry 1.0, attacking 0.7, closeness 0.9, form 0.6, quality 0.8, underdog 0.1, the model returns coolness 74.0, entertainment 76.0, story 72.0.
5. Ordering: a late-season relegation match between close teams scores higher than an early-season match with no stakes, no rivalry, and a large quality gap.
6. Early season: a team with 0 matches played uses the prior and sets `used_default`.
7. Why-watch: no text is produced when no feature passes the threshold.
8. Symmetry: swapping team A and team B gives the same scores.

## 11. Validation (Phase 6)

v0 is a hypothesis. The plan to test it:

- Collect post-match ratings from users and store them with the feature values at the time.
- Compute the correlation of each feature and the overall score with the ratings.
- Backtest on past seasons against observable excitement (goals, late goals, lead changes) where the data source supports it.
- Report results in the README, including poor ones.
- Only after enough ratings exist, fit a regression and compare it against the hand weights. Do not describe the system as machine learning before that.

## 12. Known limitations

- Weights are guesses.
- No playing-style, player, injury, or head-to-head data.
- Rivalry list is manual and incomplete.
- Stakes ignores goal difference and does not detect decided races.
- Default and prior values for early season and promoted teams are guesses.
- Free data tiers may limit history and may delay results.
