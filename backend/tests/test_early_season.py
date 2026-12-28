"""End to end with a synthetic provider: previous-season priors and cache retention."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from urllib.error import URLError

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import ingestion
from app.config import load
from app.coolness import TeamStats, calculate, rivalry_lookup
from app.jobs import refresh_and_score
from app.models import Base, Match, MatchFeature, RawResponseCache


class Provider:
    """Two games played each; team 4 was not in last season's table."""

    def __init__(self, previous=True):
        self.previous = previous
        self.seasons = []

    def get_teams(self, code):
        return {"teams": [{"id": i, "name": f"Fixture {i}"} for i in range(1, 21)]}

    def get_standings(self, code, season=None):
        if season is not None:
            self.seasons.append(season)
            if not self.previous:
                raise URLError("forbidden")
        rows = [{"team": {"id": i}, "position": i, "playedGames": 38 if season else 2, "points": 80 - i * 3 if season else max(0, 6 - i // 3),
                 "goalsFor": 4, "goalsAgainst": 3} for i in range(1, 21)]
        if season:
            rows = [row for row in rows if row["team"]["id"] != 4]
        return {"competition": {"id": 2021, "name": "Fixture league"}, "season": {"startDate": "2026-08-15"},
                "standings": [{"type": "TOTAL", "table": rows}]}

    def get_fixtures(self, code):
        now = datetime.now(timezone.utc)

        def match(match_id, home, away, when, status, goals):
            return {"id": match_id, "homeTeam": {"id": home}, "awayTeam": {"id": away}, "utcDate": when.isoformat(),
                    "status": status, "score": {"fullTime": {"home": goals, "away": goals}}}

        played = [match(100 + i * 2 + n, i + 1, 20 - i, now - timedelta(days=7 * (n + 1)), "FINISHED", 1) for i in range(10) for n in range(2)]
        return {"matches": [match(1, 1, 4, now + timedelta(days=2), "SCHEDULED", None), *played]}


@contextmanager
def refreshed(provider):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        result = refresh_and_score(session, provider, "PL", load("coolness_weights.yaml"), [])
        feature = session.scalar(select(MatchFeature))
        match = session.scalar(select(Match).where(Match.provider_id == 1))
        yield session, result, feature, match
    engine.dispose()


def test_early_season_uses_previous_table_and_promoted_prior():
    provider = Provider()
    with refreshed(provider) as (_, result, feature, _match):
        assert provider.seasons == [2025]
        assert result["scored"] == 1
        assert "quality" in feature.used_default  # team 4 is treated as promoted


def test_early_season_stays_unscored_when_previous_table_is_refused():
    with refreshed(Provider(previous=False)) as (_, result, feature, match):
        assert result["scored"] == 0 and feature is None
        assert match.unscored_reason == "Previous-season PPG is unavailable"


def test_raw_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(ingestion, "CACHE_KEEP", 3)
    provider = Provider()
    with refreshed(provider) as (session, *_):
        for _ in range(5):
            refresh_and_score(session, provider, "PL", load("coolness_weights.yaml"), [])
        assert session.scalar(select(func.count(func.distinct(RawResponseCache.fetched_at)))) == 3


def test_both_team_claims_need_each_team_to_qualify():
    config = {**load("coolness_weights.yaml"), "zones": {"title": 1}}
    strong = TeamStats("A", 1, 10, 25, 25, 10, 13)
    also = TeamStats("B", 2, 10, 23, 22, 9, 12)
    weak = TeamStats("C", 3, 10, 4, 4, 8, 1)
    assert calculate(strong, also, [strong, also, weak], config)["both"] == {"attacking", "form", "quality"}
    assert calculate(strong, weak, [strong, also, weak], config)["both"] == set()


def test_saved_pre_season_fixtures_score_zero_played_teams_from_the_prior():
    """Saved fixtures (all played=0) score via previous-season priors end to end."""
    import json
    from pathlib import Path

    fixture_dir = Path(__file__).resolve().parent / "fixtures" / "football_data"

    def payload(name):
        return json.loads((fixture_dir / name).read_text(encoding="utf-8"))

    class FixtureProvider:
        seasons = []

        def get_teams(self, code):
            return payload("teams.json")

        def get_standings(self, code, season=None):
            self.seasons.append(season)
            return payload("previous_standings.json" if season == 2029 else "standings.json")

        def get_fixtures(self, code):
            return payload("matches.json")

    provider = FixtureProvider()
    with refreshed(provider) as (session, result, feature, _match):
        assert provider.seasons == [None, 2029]
        assert result["scored"] == 2 and result["unscored"] == 0
        match = session.scalar(select(Match).where(Match.provider_id == 9001))
        assert match.unscored_reason is None
        # Both teams in match 9001 (Fixture 01 vs promoted Fixture 20) rely on priors.
        assert {"attacking", "form", "closeness", "quality"} <= set(feature.used_default)
        previous_table = payload("previous_standings.json")["standings"][0]["table"]
        league_average = sum((r["goalsFor"] + r["goalsAgainst"]) / r["playedGames"] for r in previous_table) / len(previous_table)
        home_rate = next((r["goalsFor"] + r["goalsAgainst"]) / r["playedGames"] for r in previous_table if r["team"]["id"] == 101)
        config = load("coolness_weights.yaml")
        expected_attacking = min(1.0, (home_rate + league_average) / 2 / config["goals_cap"])
        assert feature.attacking == pytest.approx(expected_attacking)


def test_curated_rivalries_load_and_are_symmetric():
    entries = load("rivalries.yaml")["rivalries"]
    assert rivalry_lookup("Arsenal FC", "Tottenham Hotspur FC", entries) == (1.0, "North London derby")
    assert rivalry_lookup("tottenham hotspur fc", "arsenal fc", entries) == (1.0, "North London derby")
    assert rivalry_lookup("Arsenal FC", "Everton FC", entries) == (0.0, None)
