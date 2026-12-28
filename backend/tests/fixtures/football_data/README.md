# Synthetic football-data.org fixtures

These JSON files are **made up**. They use the response shapes the code reads
from football-data.org v4 (`teams`, `standings` with a `TOTAL` table, and
`matches`), but every club, score and date is fictional. No live provider
response is stored in this repository.

The set is a pre-season snapshot: every team has `playedGames: 0`. That lets
tests exercise specification section 6 end to end — points-per-game and goals
come from the previous season, `Fixture 20` is absent from
`previous_standings.json` (promoted, so it gets the configured prior and the
previous season's league-average goals rate), and form uses the documented
neutral default.

Used by `backend/tests/test_provider.py` (client parsing, retry and shape
validation) and `backend/tests/test_early_season.py` (ingestion and scoring
from the saved files, with no network).
