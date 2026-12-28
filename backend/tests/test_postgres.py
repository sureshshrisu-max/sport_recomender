"""Migrations and the whole loop on a real PostgreSQL. Set TEST_DATABASE_URL to run.

The database is migrated down to empty afterwards, so point it at a throwaway one.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import load
from app.database import get_session
from app.jobs import refresh_and_score
from app.main import app
from tests.test_early_season import Provider

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def test_migrate_ingest_score_follow_and_rate(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", URL)
    backend = Path(__file__).resolve().parents[1]
    alembic = Config(str(backend / "alembic.ini"))
    alembic.set_main_option("script_location", str(backend / "alembic"))
    command.upgrade(alembic, "head")
    engine = create_engine(URL)

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with Session(engine) as session:
            assert refresh_and_score(session, Provider(), "PL", load("coolness_weights.yaml"), [])["scored"] == 1
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {client.post('/users').json()['token']}"}
            team = next(t for t in client.get("/teams").json() if t["name"] == "Fixture 4")
            body = {"clubs": [{"team_id": team["id"], "relation_type": "main"}]}
            assert client.put("/me/clubs", headers=headers, json=body).status_code == 200
            match = client.get("/matches/upcoming", headers=headers).json()[0]
            assert match["personal_score"] == match["coolness"] + 30
            rating = {"match_id": match["id"], "watched": True, "rating": 4}
            assert client.post("/feedback", headers=headers, json=rating).status_code == 201
            assert client.post("/feedback", headers=headers, json=rating).status_code == 409
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        command.downgrade(alembic, "base")
