"""Rate limiting for POST /users and POST /feedback (synthetic fixtures only)."""

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main
from app.auth import hash_token
from app.database import get_session
from app.main import app
from app.models import Base, Competition, Match, Team, User
from app.rate_limit import FixedWindowRateLimiter, client_key, env_positive_int


def test_limiter_allows_budget_then_rejects_with_retry_after():
    now = [1000.0]
    limiter = FixedWindowRateLimiter(2, window_seconds=60, clock=lambda: now[0])
    limiter.check("key")
    limiter.check("key")
    with pytest.raises(HTTPException) as excinfo:
        limiter.check("key")
    assert excinfo.value.status_code == 429
    assert excinfo.value.headers["Retry-After"] == "60"
    now[0] += 61  # Next fixed window: the budget is available again.
    limiter.check("key")


def test_limiter_keys_are_independent_and_resettable():
    limiter = FixedWindowRateLimiter(1, window_seconds=60, clock=lambda: 0.0)
    limiter.check("a")
    limiter.check("b")  # A different key has its own budget.
    with pytest.raises(HTTPException):
        limiter.check("a")
    limiter.reset("a")
    limiter.check("a")


def test_env_positive_int_rejects_bad_values(monkeypatch):
    monkeypatch.setenv("FANFORGE_TEST_LIMIT", "7")
    assert env_positive_int("FANFORGE_TEST_LIMIT", 20) == 7
    monkeypatch.delenv("FANFORGE_TEST_LIMIT")
    assert env_positive_int("FANFORGE_TEST_LIMIT", 20) == 20
    monkeypatch.setenv("FANFORGE_TEST_LIMIT", "0")
    with pytest.raises(ValueError):
        env_positive_int("FANFORGE_TEST_LIMIT", 20)


class _Request:
    def __init__(self, headers=None, host="203.0.113.9"):
        self.headers = headers or {}
        self.client = type("Client", (), {"host": host})()


def test_client_key_ignores_forwarded_for_unless_proxy_is_trusted(monkeypatch):
    monkeypatch.delenv("FANFORGE_TRUST_PROXY", raising=False)
    spoofed = _Request({"x-forwarded-for": "198.51.100.1, 203.0.113.9"})
    assert client_key(spoofed) == "203.0.113.9"
    monkeypatch.setenv("FANFORGE_TRUST_PROXY", "true")
    assert client_key(spoofed) == "198.51.100.1"


@pytest.fixture
def client_and_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Competition(id=1, name="Fixture league"),
            Team(id=1, name="Fixture A"), Team(id=2, name="Fixture B"),
            User(id=1, token_hash=hash_token("test-token")),
        ])
        session.flush()
        session.add(Match(id=1, competition_id=1, home_team_id=1, away_team_id=2,
                          kickoff_at=datetime.now(timezone.utc), status="SCHEDULED"))
        session.add(Match(id=2, competition_id=1, home_team_id=2, away_team_id=1,
                          kickoff_at=datetime.now(timezone.utc), status="SCHEDULED"))
        session.commit()

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, engine
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def tight_limits():
    """Shrink the app-wide limiters for one test, then restore the old budgets."""
    original = (main.signup_limiter.limit, main.feedback_limiter.limit)
    main.signup_limiter.reset()
    main.feedback_limiter.reset()
    yield
    main.signup_limiter.limit, main.feedback_limiter.limit = original
    main.signup_limiter.reset()
    main.feedback_limiter.reset()


def test_signup_endpoint_is_rate_limited(client_and_engine, tight_limits):
    client, _ = client_and_engine
    main.signup_limiter.limit = 2
    assert client.post("/users").status_code == 201
    assert client.post("/users").status_code == 201
    rejected = client.post("/users")
    assert rejected.status_code == 429
    assert rejected.json()["detail"] == "Too many requests. Please try again later."
    assert int(rejected.headers["Retry-After"]) >= 1


def test_feedback_endpoint_is_rate_limited_per_user(client_and_engine, tight_limits):
    client, _ = client_and_engine
    main.feedback_limiter.limit = 2
    body = {"match_id": 1, "watched": True, "rating": 4}
    assert client.post("/feedback", json=body).status_code == 201
    # A repeat attempt still counts (and correctly reports the duplicate).
    assert client.post("/feedback", json=body).status_code == 409
    rejected = client.post("/feedback", json={**body, "match_id": 2})
    assert rejected.status_code == 429
    assert int(rejected.headers["Retry-After"]) >= 1
