"""Synthetic response fixtures; no provider requests are made."""
import copy

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.ingestion import refresh_competition
from app.models import Base, Competition, Match, MatchFeature, RawResponseCache, StandingsSnapshot, Team


class SyntheticProvider:
    def get_teams(self, code):
        return {"teams": [{"id": 101, "name": "Fixture A"}, {"id": 102, "name": "Fixture B"}]}

    def get_standings(self, code):
        return {"competition": {"id": 100, "name": "Fixture league"}, "standings": [{"type": "TOTAL", "table": [{"team": {"id": 101}, "position": 1, "playedGames": 1, "points": 3, "goalsFor": 2, "goalsAgainst": 0}, {"team": {"id": 102}, "position": 2, "playedGames": 1, "points": 0, "goalsFor": 0, "goalsAgainst": 2}]}]}

    def get_fixtures(self, code):
        return {"matches": [{"id": 1001, "homeTeam": {"id": 101}, "awayTeam": {"id": 102}, "utcDate": "2030-01-01T12:00:00Z", "status": "SCHEDULED", "score": {"fullTime": {"home": None, "away": None}}}]}


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_ingestion_upserts_and_stores_snapshots_and_cache():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        assert refresh_competition(session, SyntheticProvider(), "PL") == {"teams": 2, "standings": 2, "matches_received": 1}
        refresh_competition(session, SyntheticProvider(), "PL")
        assert [count(session, m) for m in (Competition, Team, Match, StandingsSnapshot, RawResponseCache)] == [1, 2, 1, 4, 6]
        match = session.scalar(select(Match))
        assert (match.provider_id, match.status, match.home_goals) == (1001, "SCHEDULED", None)
    engine.dispose()


def test_ingestion_rolls_back_on_bad_standings():
    class Broken(SyntheticProvider):
        def get_standings(self, code):
            data = copy.deepcopy(super().get_standings(code))
            data["standings"][0]["table"][0]["team"]["id"] = 999
            return data

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        with pytest.raises(KeyError):
            refresh_competition(session, Broken(), "PL")
        assert [count(session, m) for m in (Competition, Team, Match, StandingsSnapshot, RawResponseCache)] == [0, 0, 0, 0, 0]
    engine.dispose()


def test_refresh_invalidates_old_scores():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        refresh_competition(session, SyntheticProvider(), "PL")
        match = session.scalar(select(Match))
        session.add(MatchFeature(match_id=match.id, coolness=50))
        session.commit()
        refresh_competition(session, SyntheticProvider(), "PL")
        assert count(session, MatchFeature) == 0
        assert session.scalar(select(Match)).unscored_reason == "Awaiting score after data refresh"
        assert count(session, RawResponseCache) == 6
    engine.dispose()
