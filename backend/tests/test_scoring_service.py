"""All teams, standings, and matches below are synthetic test fixtures."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import Base, Competition, Match, MatchFeature, RawResponseCache, StandingsSnapshot, Team
from app.scoring_service import score_match


def config():
    return yaml.safe_load((Path(__file__).resolve().parents[2] / "config/coolness_weights.yaml").read_text())


def test_database_score_and_unscored_missing_form():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add(Competition(id=1, name="Fixture league", provider_id=1))
        session.add_all([Team(id=i, name=f"Fixture {i}", provider_id=i) for i in range(1, 21)])
        session.flush()
        for i in range(1, 21):
            session.add(StandingsSnapshot(competition_id=1, team_id=i, captured_at=now, position=i, played=10, points=40 - i, goals_for=15, goals_against=10))
        session.add(Match(id=1, provider_id=100, competition_id=1, home_team_id=1, away_team_id=2, kickoff_at=now + timedelta(days=1), status="SCHEDULED"))
        ids = [100]
        for index in range(5):
            for team in (1, 2):
                match_id = 10 + index * 2 + team
                ids.append(match_id)
                session.add(Match(id=match_id, provider_id=match_id, competition_id=1, home_team_id=team, away_team_id=3, kickoff_at=now - timedelta(days=index + 1), status="FINISHED", home_goals=2, away_goals=1))
        session.add(RawResponseCache(competition_code="PL", resource="matches", fetched_at=now, payload={"matches": [{"id": value} for value in ids]}))
        session.commit()
        assert score_match(session, 1, config(), "PL", []) is True
        session.commit()
        saved = session.scalar(select(MatchFeature).where(MatchFeature.match_id == 1))
        assert saved.coolness is not None and 0 <= saved.coolness <= 100
        assert saved.weights_version == "v0" and saved.standings_snapshot_id is not None
        # Remove one required result; the previous score must not survive.
        result = session.get(Match, 11)
        result.status = "POSTPONED"
        session.flush()
        assert score_match(session, 1, config(), "PL", []) is False
        session.commit()
        assert session.scalar(select(MatchFeature).where(MatchFeature.match_id == 1)) is None
        assert "Not enough completed" in session.get(Match, 1).unscored_reason
    engine.dispose()


def test_missing_snapshot_is_not_scored():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Competition(id=1, name="Fixture league"))
        session.add_all([Team(id=1, name="Fixture A"), Team(id=2, name="Fixture B")])
        session.flush()
        session.add(Match(id=1, competition_id=1, home_team_id=1, away_team_id=2, kickoff_at=datetime.now(timezone.utc), status="SCHEDULED"))
        session.commit()
        assert score_match(session, 1, config(), "PL", []) is False
        assert session.get(Match, 1).unscored_reason == "No standings snapshot"
    engine.dispose()


def test_shared_context_gives_same_scores_with_far_fewer_queries():
    from sqlalchemy import event

    from app.scoring_service import ScoringContext

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add(Competition(id=1, name="Fixture league", provider_id=1))
        session.add_all([Team(id=i, name=f"Fixture {i}", provider_id=i) for i in range(1, 21)])
        session.flush()
        for i in range(1, 21):
            session.add(StandingsSnapshot(competition_id=1, team_id=i, captured_at=now, position=i, played=10, points=40 - i, goals_for=15 + i, goals_against=10))
        ids = []
        upcoming = []
        for k in range(20):  # twenty upcoming matches; each team appears in several
            home, away = (k % 10) + 1, (k % 10) + 11
            upcoming.append(100 + k)
            ids.append(100 + k)
            session.add(Match(id=100 + k, provider_id=100 + k, competition_id=1, home_team_id=home, away_team_id=away, kickoff_at=now + timedelta(days=1 + k), status="SCHEDULED"))
            for index in range(5):
                for team in (home, away):
                    mid = 1000 + k * 100 + index * 2 + (team - home)
                    ids.append(mid)
                    session.add(Match(id=mid, provider_id=mid, competition_id=1, home_team_id=team, away_team_id=(team % 20) + 1 if (team % 20) + 1 not in (home, away) else 20, kickoff_at=now - timedelta(days=index + 1), status="FINISHED", home_goals=2, away_goals=index % 3))
        session.add(RawResponseCache(competition_code="PL", resource="matches", fetched_at=now, payload={"matches": [{"id": value} for value in ids]}))
        session.commit()

        counts = {"n": 0}

        @event.listens_for(engine, "before_cursor_execute")
        def count(*_):
            counts["n"] += 1

        def run(shared):
            counts["n"] = 0
            context = ScoringContext(session, 1, "PL") if shared else None
            results = [score_match(session, m, config(), "PL", [], context=context) for m in upcoming]
            session.commit()
            scores = {f.match_id: f.coolness for f in session.scalars(select(MatchFeature))}
            return results, scores, counts["n"]

        slow_results, slow_scores, slow_queries = run(False)
        fast_results, fast_scores, fast_queries = run(True)
    assert all(slow_results) and slow_results == fast_results
    assert fast_scores == slow_scores
    assert fast_queries < slow_queries * 0.6, (fast_queries, slow_queries)
    engine.dispose()
