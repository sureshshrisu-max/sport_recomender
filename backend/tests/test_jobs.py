"""Scheduled job tests use synthetic responses and never contact the provider."""
from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.jobs import refresh_and_score
from app.models import Base, Match, MatchFeature, RawResponseCache
from test_ingestion import SyntheticProvider


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def config():
    return yaml.safe_load((Path(__file__).resolve().parents[2] / "config/coolness_weights.yaml").read_text())


def test_job_refreshes_and_records_unscored_missing_priors():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        result = refresh_and_score(session, SyntheticProvider(), "PL", config(), [])
        assert result == {"teams": 2, "standings": 2, "matches_received": 1, "scored": 0, "unscored": 1}
        assert "Previous-season PPG" in session.scalar(select(Match)).unscored_reason
        assert count(session, RawResponseCache) == 3
    engine.dispose()


def test_job_rolls_back_refresh_and_old_score_if_scoring_fails(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        refresh_and_score(session, SyntheticProvider(), "PL", config(), [])
        match = session.scalar(select(Match))
        session.add(MatchFeature(match_id=match.id, coolness=50))
        session.commit()

        def fail(*args, **kwargs):
            raise RuntimeError("synthetic scoring failure")

        monkeypatch.setattr("app.jobs.score_match", fail)
        with pytest.raises(RuntimeError, match="synthetic scoring failure"):
            refresh_and_score(session, SyntheticProvider(), "PL", config(), [])
        assert count(session, RawResponseCache) == 3
        assert session.scalar(select(MatchFeature)).coolness == 50
    engine.dispose()


def test_once_runs_one_refresh_and_exits(monkeypatch):
    from app import jobs

    engine = create_engine("sqlite://")
    calls = []
    monkeypatch.setenv("FOOTBALL_DATA_API_KEY", "synthetic-only")
    monkeypatch.setattr(jobs, "get_engine", lambda: engine)
    monkeypatch.setattr(jobs, "refresh_and_score", lambda session, provider, code, config, rivalries: calls.append(code) or {"teams": 0})
    jobs.main(["--once"])
    assert calls == ["PL"]
