"""Synthetic feedback, not user data."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.feedback_analysis import feedback_correlations
from app.models import Base, Competition, Match, MatchFeedback, Team, User
from datetime import datetime, timezone


def test_correlations_and_default_exclusion():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Competition(id=1, name="Fixture league"), Team(id=1, name="A"), Team(id=2, name="B"), User(id=1), User(id=2), User(id=3)])
        session.flush()
        session.add(Match(id=1, competition_id=1, home_team_id=1, away_team_id=2, kickoff_at=datetime.now(timezone.utc)))
        session.flush()
        for i in range(1, 4):
            session.add(MatchFeedback(match_id=1, user_id=i, watched=True, rating=i, score_snapshot={"features": {"stakes": i / 3, "form": i / 3}, "coolness": 20 * i, "used_default": ["form"] if i == 3 else []}))
        session.commit()
        result = {item["feature"]: item for item in feedback_correlations(session)}
        assert result["stakes"]["n"] == 3
        assert abs(result["stakes"]["correlation"] - 1) < 1e-9
        assert result["form"]["n"] == 2
        assert result["coolness"]["n"] == 2
        assert result["rivalry"]["n"] == 0 and result["rivalry"]["correlation"] is None
    engine.dispose()
