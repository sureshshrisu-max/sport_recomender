"""Initial persistence schema; football data is supplied by a future provider."""

from datetime import datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RelationType(str, Enum):
    main = "main"
    secondary = "secondary"
    discovering = "discovering"
    admired = "admired"
    rival = "rival"
    storyline = "storyline"


class Competition(Base):
    __tablename__ = "competitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(255))


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(255))


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    status: Mapped[str | None] = mapped_column(String(40))
    unscored_reason: Mapped[str | None] = mapped_column(String(500))
    home_goals: Mapped[int | None] = mapped_column(Integer)
    away_goals: Mapped[int | None] = mapped_column(Integer)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    kickoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StandingsSnapshot(Base):
    __tablename__ = "standings_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    position: Mapped[int] = mapped_column(Integer)
    played: Mapped[int | None] = mapped_column(Integer)
    points: Mapped[int | None] = mapped_column(Integer)
    goals_for: Mapped[int | None] = mapped_column(Integer)
    goals_against: Mapped[int | None] = mapped_column(Integer)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    # SHA-256 of the bearer token; the token itself is never stored.
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)


class UserClubRelation(Base):
    __tablename__ = "user_club_relations"
    __table_args__ = (UniqueConstraint("user_id", "team_id", "relation_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    relation_type: Mapped[RelationType] = mapped_column(SAEnum(RelationType, name="relation_type"))


class MatchFeature(Base):
    __tablename__ = "match_features"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), unique=True)
    # Nullable while migrating existing rows; incomplete rows are never ranked.
    stakes: Mapped[float | None] = mapped_column(Float)
    rivalry: Mapped[float | None] = mapped_column(Float)
    attacking: Mapped[float | None] = mapped_column(Float)
    closeness: Mapped[float | None] = mapped_column(Float)
    form: Mapped[float | None] = mapped_column(Float)
    quality: Mapped[float | None] = mapped_column(Float)
    underdog: Mapped[float | None] = mapped_column(Float)
    used_default: Mapped[list | None] = mapped_column(JSON)
    weights_version: Mapped[str | None] = mapped_column(String(40))
    coolness: Mapped[float | None] = mapped_column(Float)
    entertainment: Mapped[float | None] = mapped_column(Float)
    story: Mapped[float | None] = mapped_column(Float)
    stake_details: Mapped[dict | None] = mapped_column(JSON)
    reasons: Mapped[list | None] = mapped_column(JSON)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    standings_snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("standings_snapshots.id"))


class MatchFeedback(Base):
    __tablename__ = "match_feedback"
    __table_args__ = (
        CheckConstraint("rating IS NULL OR (rating >= 1 AND rating <= 5)", name="ck_feedback_rating"),
        UniqueConstraint("user_id", "match_id", name="uq_feedback_user_match"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    watched: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class RawResponseCache(Base):
    __tablename__ = "raw_response_cache"
    id: Mapped[int] = mapped_column(primary_key=True)
    competition_code: Mapped[str] = mapped_column(String(32))
    resource: Mapped[str] = mapped_column(String(32))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict] = mapped_column(JSON)
