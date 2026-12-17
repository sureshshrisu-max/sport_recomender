from datetime import datetime, timezone

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.models import (
    Competition,
    Match,
    MatchFeature,
    MatchFeedback,
    RelationType,
    StandingsSnapshot,
    Team,
    User,
    UserClubRelation,
)


def test_fresh_migration_and_round_trip(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add_all([Competition(id=1, name="Fixture league"), Team(id=1, name="Home"), Team(id=2, name="Away"), User(id=1)])
        session.flush()
        session.add(Match(id=1, competition_id=1, home_team_id=1, away_team_id=2, kickoff_at=now))
        session.flush()
        session.add_all([
            StandingsSnapshot(id=1, competition_id=1, team_id=1, captured_at=now, position=1),
            UserClubRelation(id=1, user_id=1, team_id=1, relation_type=RelationType.main),
            MatchFeature(id=1, match_id=1),
            MatchFeedback(id=1, match_id=1, user_id=1),
        ])
        session.commit()
    with Session(engine) as session:
        for model in (Competition, Team, Match, StandingsSnapshot, User, UserClubRelation, MatchFeature, MatchFeedback):
            assert session.scalars(select(model)).first() is not None
        assert session.get(UserClubRelation, 1).relation_type == RelationType.main
    engine.dispose()
