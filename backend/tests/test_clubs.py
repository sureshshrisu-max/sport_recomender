"""Accounts and personal ranking, using synthetic fixtures."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.coolness import FEATURES
from app.database import get_session
from app.main import app
from app.models import Base, Competition, Match, MatchFeature, Team, User


@pytest.fixture
def client_and_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    kickoff = datetime.now(timezone.utc) + timedelta(days=1)
    with Session(engine) as session:
        session.add(Competition(id=1, name="Fixture league"))
        session.add_all([Team(id=i, name=f"Fixture {i}") for i in range(1, 5)])
        session.flush()
        for match_id, home, away, coolness in ((1, 1, 2, 80), (2, 3, 4, 60)):
            session.add(Match(id=match_id, competition_id=1, home_team_id=home, away_team_id=away, kickoff_at=kickoff, status="SCHEDULED"))
            session.flush()
            session.add(MatchFeature(match_id=match_id, **{name: 0.5 for name in FEATURES}, coolness=coolness, entertainment=50, story=50,
                                     weights_version="v0", used_default=[], reasons=[], computed_at=kickoff))
        session.commit()

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, engine
    app.dependency_overrides.clear()
    engine.dispose()


def signup(client):
    body = client.post("/users").json()
    return {"Authorization": f"Bearer {body['token']}"}, body


def test_token_is_stored_only_as_a_hash(client_and_engine):
    client, engine = client_and_engine
    _, body = signup(client)
    with Session(engine) as session:
        stored = session.scalar(select(User).where(User.id == body["id"])).token_hash
    assert stored != body["token"] and len(stored) == 64


def test_following_a_club_changes_ranking_and_explains_why(client_and_engine):
    client, _ = client_and_engine
    headers, _ = signup(client)
    assert [m["id"] for m in client.get("/matches/upcoming", headers=headers).json()] == [1, 2]
    saved = client.put("/me/clubs", headers=headers, json={"clubs": [{"team_id": 3, "relation_type": "main"}]})
    assert saved.json() == [{"team_id": 3, "name": "Fixture 3", "relation_type": "main"}]
    ranked = client.get("/matches/upcoming", headers=headers).json()
    assert [m["id"] for m in ranked] == [2, 1]
    assert ranked[0]["coolness"] == 60 and ranked[0]["personal_score"] == 90
    assert ranked[0]["personal_reasons"] == ["Fixture 3 is your main club."]
    assert ranked[1]["personal_reasons"] == []
    anonymous = client.get("/matches/upcoming").json()
    assert [m["id"] for m in anonymous] == [1, 2] and "personal_score" not in anonymous[0]


@pytest.mark.parametrize("clubs,status", [
    ([{"team_id": 99, "relation_type": "main"}], 404),
    ([{"team_id": 1, "relation_type": "main"}, {"team_id": 2, "relation_type": "main"}], 422),
    ([{"team_id": 1, "relation_type": "main"}, {"team_id": 1, "relation_type": "main"}], 422),
    ([{"team_id": 1, "relation_type": "nonsense"}], 422),
])
def test_club_validation(client_and_engine, clubs, status):
    client, _ = client_and_engine
    headers, _ = signup(client)
    assert client.put("/me/clubs", headers=headers, json={"clubs": clubs}).status_code == status


def test_clubs_need_a_token_and_bad_tokens_are_rejected(client_and_engine):
    client, _ = client_and_engine
    assert client.get("/me/clubs").status_code == 401
    assert client.get("/matches/upcoming", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert [t["name"] for t in client.get("/teams").json()] == [f"Fixture {i}" for i in range(1, 5)]
