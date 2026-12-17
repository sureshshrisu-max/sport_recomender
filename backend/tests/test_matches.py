"""These records are synthetic test fixtures, not provider data."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import get_session
from app.main import app
from app.models import Base, Competition, Match, MatchFeature, Team


def test_match_endpoints_rank_only_complete_upcoming_scores():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add_all([Competition(id=1, name="Fixture league"), Team(id=1, name="Fixture A"), Team(id=2, name="Fixture B")])
        session.flush()
        for i in range(1, 5):
            session.add(Match(id=i, competition_id=1, home_team_id=1, away_team_id=2, status="SCHEDULED", kickoff_at=now + timedelta(days=1 if i != 4 else -1)))
        session.flush()
        for i, score in ((1, 55), (2, 75), (4, 90)):
            session.add(MatchFeature(match_id=i, stakes=0.5, rivalry=0, attacking=0.5, closeness=0.5, form=0.5, quality=0.5, underdog=0.5, coolness=score, entertainment=50, story=50, weights_version="v0", used_default=[], reasons=[], computed_at=now))
        session.add(MatchFeature(match_id=3))
        session.commit()

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            response = client.get("/matches/upcoming")
            assert response.status_code == 200
            assert [item["id"] for item in response.json()] == [2, 1]
            assert response.json()[0]["features"]["stakes"] == 0.5
            assert "discovery" not in response.json()[0]
            assert client.get("/matches/3").json()["scored"] is False
            assert client.get("/matches/1").json()["scored"] is True
            assert client.get("/matches/999").status_code == 404
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
