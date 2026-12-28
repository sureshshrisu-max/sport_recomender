# Specification audit: sections 6, 7 and 10

Audit of `docs/coolness-v0.md` against the code and tests, 2026-12-28.
Verdicts: **Met** (implemented and tested), **Met with deviation** (deliberate,
documented difference), **Not encodable as written** (the literal text cannot
happen under the formula; a testable substitute is encoded instead).

## Section 6 — early season and missing data

| Requirement | Verdict | Evidence |
|---|---|---|
| `played < 5`: blend current and prior ppg, prior from previous-season standings | Met | `ppg()` in `backend/app/coolness.py`; exact-value test in `tests/test_spec_audit.py`; prior fetched in `backend/app/ingestion.py`, refused requests leave matches unscored |
| Promoted teams use `promoted_prior_ppg`, labelled a guess | Met | Config comment + value 1.0; treated as promoted when absent from previous table (`scoring_service.py`) |
| `played = 0`: ppg entirely from prior | Met | `ppg()`; test |
| `played = 0`: form is neutral 0.5, recorded as default | Met | `form()` returns `(0.5, True)`; flagged via `used_default` |
| Features that used a default set `used_default` | Met, extended | Flags for attacking/closeness/form/quality/underdog in `calculate()`; see goals row below |
| Missing data with no documented default → unscored with reason | Met | `MissingData` → `unscored_reason` in `scoring_service.score_match`; missing prior, missing goals, incomplete standings all covered by tests |
| Goals per game at `played = 0` | **Gap found and fixed** | The section was silent, so the match was unscored. Now the previous season's goals rate (league average for promoted teams) is used and flagged; "both teams" attacking claims are suppressed for prior-based rates. Spec amended; tests in `test_spec_audit.py` and the saved-fixture test in `test_early_season.py` |

## Section 7 — why-watch text

| Requirement | Verdict | Evidence |
|---|---|---|
| Contribution = weight × value; take the two highest | Met | `why_watch()` ranks by contribution and renders at most two; the third passing feature is not backfilled (tested) |
| Keep only features ≥ `reason_threshold` (default 0.6); no generic fallback | Met | Boundary test at exactly 0.6 and at 0.59 |
| Templates use only stored values and invent nothing | Met with deviation | "Both teams/sides" templates render only when `calculate()` proves each team passes on its own (pre-existing truthful-reasons decision); a notable (0.5) rivalry renders no text because only a major derby supports the "bigger fixtures" claim; stakes wording states direction/zone/gap from stored stake details |
| Stakes template needs the producing zone and gap | Met | `team_stake()` returns `(value, zone, gap)`; wording tests cover title/top-four/Europe/relegation |

## Section 10 — tests

| # | Requirement | Verdict | Evidence |
|---|---|---|---|
| 1 | Weights sum to 1; test fails otherwise | Met | `test_coolness.py`, plus invalid/missing-weight cases in `test_spec_audit.py` |
| 2 | Features in [0, 1] incl. edge cases | Met with deviation | All-zero/all-one and out-of-range in `test_spec_audit.py`; zero games remaining (stake 0), equal teams (closeness 1). Rank gap 0 cannot occur between distinct teams — duplicate ranks are rejected as inconsistent standings (tested as `MissingData`) |
| 3 | Stakes worked check ≈ 0.795 | Met | `test_coolness.py` |
| 4 | Composite example → 74 / 76 / 72 | Met | `test_coolness.py` |
| 5 | Late relegation close match beats early no-stakes mismatch | **Not encodable as written** | Early-season "no stakes" cannot happen: reach grows with games remaining, so gaps measurable after a few games always count, and the stake formula has a 0.5 floor factor. Encoded instead as the ordering property (stakes and coolness both higher late) with a mismatched early fixture; see `test_spec_audit.py` |
| 6 | Zero-played team uses prior and sets `used_default` | Met (extended) | Previously the full match was unscored; now scored from the prior with flags on attacking/form/closeness/quality (see section 6 above) |
| 7 | No text when nothing passes the threshold | Met | `test_coolness.py` |
| 8 | Swapping A and B gives the same scores | Met | `test_coolness.py` (features and scores; reason wording is team-named by design) |

## Outcome

Two findings were acted on in the same change: the section 6 goals gap
(zero-played teams now score from the previous season) and the missing
section 10 edge/ordering tests. The remaining deviations are the
pre-existing truthful-reasons choices recorded in `docs/DECISIONS.md`;
nothing in sections 6, 7 or 10 is known to be unimplemented besides the two
"not encodable as written" items explained above.
