"""Feedback tests use synthetic local fixtures, never provider data."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import hash_token
from app.database import get_session
from app.main import app
from app.models import Base, Competition, Match, MatchFeedback, Team, User


@pytest.fixture
def client_and_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Competition(id=1, name="Fixture league"), Team(id=1, name="Fixture A"), Team(id=2, name="Fixture B"), User(id=1, token_hash=hash_token("test-token"))])
        session.flush()
        session.add(Match(id=1, competition_id=1, home_team_id=1, away_team_id=2, kickoff_at=datetime.now(timezone.utc)))
        session.commit()

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_feedback_is_stored(client_and_engine):
    client, engine = client_and_engine
    response = client.post("/feedback", json={"match_id": 1, "watched": True, "rating": 4})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "match_id": 1, "user_id": 1, "watched": True, "rating": 4}
    with Session(engine) as session:
        saved = session.scalar(select(MatchFeedback))
        assert (saved.match_id, saved.user_id, saved.watched, saved.rating) == (1, 1, True, 4)


@pytest.mark.parametrize("payload,status", [
    ({"match_id": 1, "watched": True, "rating": 6}, 422),
    ({"match_id": 1, "watched": False, "rating": 3}, 422),
    ({"match_id": 2, "watched": True, "rating": 3}, 404),
])
def test_feedback_validation(client_and_engine, payload, status):
    client, _ = client_and_engine
    assert client.post("/feedback", json=payload).status_code == status


def test_feedback_preserves_score_snapshot(client_and_engine):
    from app.models import MatchFeature

    client, engine = client_and_engine
    with Session(engine) as session:
        session.add(MatchFeature(match_id=1, stakes=0.8, rivalry=1, attacking=0.7, closeness=0.9, form=0.6, quality=0.8, underdog=0.1, coolness=74, entertainment=76, story=72, weights_version="v0", used_default=[], reasons=[], computed_at=datetime.now(timezone.utc)))
        session.commit()
    response = client.post("/feedback", json={"match_id": 1, "watched": True, "rating": 5})
    assert response.status_code == 201
    with Session(engine) as session:
        feature = session.scalar(select(MatchFeature))
        feature.stakes = 0.1
        feature.coolness = 12
        session.commit()
        saved = session.scalar(select(MatchFeedback))
        assert saved.score_snapshot["features"]["stakes"] == 0.8
        assert saved.score_snapshot["coolness"] == 74
        assert saved.score_snapshot["weights_version"] == "v0"


def test_duplicate_feedback_is_rejected(client_and_engine):
    client, _ = client_and_engine
    body = {"match_id": 1, "watched": True, "rating": 4}
    assert client.post("/feedback", json=body).status_code == 201
    assert client.post("/feedback", json={**body, "rating": 2}).status_code == 409


def test_feedback_requires_a_valid_token(client_and_engine):
    client, _ = client_and_engine
    body = {"match_id": 1, "watched": True, "rating": 4}
    assert client.post("/feedback", json=body, headers={"Authorization": "Bearer wrong"}).status_code == 401
    del client.headers["Authorization"]
    assert client.post("/feedback", json=body).status_code == 401
