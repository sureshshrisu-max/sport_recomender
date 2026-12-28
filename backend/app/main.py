from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator
from starlette.requests import Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.auth import current_user, hash_token, new_token, optional_user
from app.config import load
from app.coolness import FEATURES
from app.database import get_session
from app.models import Match, MatchFeature, MatchFeedback, RelationType, Team, User, UserClubRelation
from app.personalization import personalize
from app.rate_limit import FixedWindowRateLimiter, client_key, env_positive_int

app = FastAPI(title="FanForge")

# Per-process budgets (see app/rate_limit.py): sign-ups per client IP and
# ratings per account, each per minute. Tune in .env before public use.
signup_limiter = FixedWindowRateLimiter(env_positive_int("FANFORGE_USER_RATE_LIMIT", 20))
feedback_limiter = FixedWindowRateLimiter(env_positive_int("FANFORGE_FEEDBACK_RATE_LIMIT", 60))


def _limit_signup(request: Request) -> None:
    signup_limiter.check(client_key(request))


def _limit_feedback(user: Annotated[User, Depends(current_user)]) -> None:
    feedback_limiter.check(f"user:{user.id}")


_REQUIRED_SCORE_FIELDS = (*FEATURES, "coolness", "entertainment", "story", "weights_version", "used_default", "reasons", "computed_at")
SessionDep = Annotated[Session, Depends(get_session)]


class FeedbackCreate(BaseModel):
    match_id: int = Field(gt=0)
    watched: bool
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)

    @model_validator(mode="after")
    def validate_rating(self):
        if self.rating is not None and not self.watched:
            raise ValueError("A rating requires watched to be true")
        return self


class FeedbackResponse(FeedbackCreate):
    id: int
    user_id: int


class ClubRelation(BaseModel):
    team_id: int = Field(gt=0)
    relation_type: RelationType


class ClubRelations(BaseModel):
    clubs: list[ClubRelation] = Field(max_length=40)

    @model_validator(mode="after")
    def validate_clubs(self):
        if len({(c.team_id, c.relation_type) for c in self.clubs}) != len(self.clubs):
            raise ValueError("Duplicate club relation")
        if sum(c.relation_type == RelationType.main for c in self.clubs) > 1:
            raise ValueError("Only one main club is allowed")
        return self


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/users", status_code=201, dependencies=[Depends(_limit_signup)])
def create_user(session: SessionDep) -> dict:
    # The token is returned once, so sign-ups are rate limited per client IP.
    token = new_token()
    user = User(token_hash=hash_token(token))
    session.add(user)
    session.commit()
    return {"id": user.id, "token": token}


@app.get("/teams")
def teams(session: SessionDep) -> list[dict]:
    return [{"id": team.id, "name": team.name} for team in session.scalars(select(Team).order_by(Team.name, Team.id))]


def _clubs(session: Session, user_id: int) -> list[dict]:
    rows = session.execute(select(UserClubRelation, Team).join(Team, Team.id == UserClubRelation.team_id)
                           .where(UserClubRelation.user_id == user_id).order_by(Team.name, UserClubRelation.id))
    return [{"team_id": team.id, "name": team.name, "relation_type": row.relation_type.value} for row, team in rows]


@app.get("/me/clubs")
def my_clubs(session: SessionDep, user: Annotated[User, Depends(current_user)]) -> list[dict]:
    return _clubs(session, user.id)


@app.put("/me/clubs")
def set_my_clubs(payload: ClubRelations, session: SessionDep, user: Annotated[User, Depends(current_user)]) -> list[dict]:
    wanted = {club.team_id for club in payload.clubs}
    if wanted and len(session.scalars(select(Team.id).where(Team.id.in_(wanted))).all()) != len(wanted):
        raise HTTPException(status_code=404, detail="Team not found")
    session.execute(delete(UserClubRelation).where(UserClubRelation.user_id == user.id))
    session.add_all(UserClubRelation(user_id=user.id, team_id=c.team_id, relation_type=c.relation_type) for c in payload.clubs)
    session.commit()
    return _clubs(session, user.id)


@app.post("/feedback", response_model=FeedbackResponse, status_code=201, dependencies=[Depends(_limit_feedback)])
def create_feedback(payload: FeedbackCreate, session: SessionDep, user: Annotated[User, Depends(current_user)]):
    if session.get(Match, payload.match_id) is None:
        raise HTTPException(status_code=404, detail="Match not found")
    stored = session.scalar(select(MatchFeature).where(MatchFeature.match_id == payload.match_id))
    snapshot = None
    if stored is not None and all(getattr(stored, name) is not None for name in _REQUIRED_SCORE_FIELDS):
        snapshot = {"features": {name: getattr(stored, name) for name in FEATURES},
                    "coolness": stored.coolness, "entertainment": stored.entertainment,
                    "story": stored.story, "weights_version": stored.weights_version,
                    "used_default": stored.used_default, "computed_at": stored.computed_at.isoformat(),
                    "standings_snapshot_id": stored.standings_snapshot_id}
    feedback = MatchFeedback(**payload.model_dump(), user_id=user.id, score_snapshot=snapshot)
    session.add(feedback)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Feedback already exists for this user and match")
    session.refresh(feedback)
    return FeedbackResponse(id=feedback.id, user_id=feedback.user_id, **payload.model_dump())


def _match_result(match: Match, feature: MatchFeature | None, home: Team, away: Team,
                  relations: dict[int, list[str]] | None = None, boosts: dict | None = None) -> dict:
    result = {"id": match.id, "competition_id": match.competition_id,
              "home_team": {"id": home.id, "name": home.name},
              "away_team": {"id": away.id, "name": away.name}, "kickoff_at": match.kickoff_at}
    if feature is None or any(getattr(feature, name) is None for name in _REQUIRED_SCORE_FIELDS):
        return {**result, "scored": False, "unscored_reason": match.unscored_reason or "Score not available"}
    result = {**result, "scored": True, "coolness": feature.coolness,
              "entertainment": feature.entertainment, "story": feature.story,
              "features": {name: getattr(feature, name) for name in FEATURES},
              "weights_version": feature.weights_version, "used_default": feature.used_default,
              "why_watch": feature.reasons, "computed_at": feature.computed_at}
    if relations:
        score, reasons = personalize(feature.coolness, [(home.id, home.name), (away.id, away.name)], relations, boosts)
        result["personal_score"], result["personal_reasons"] = score, reasons
    return result


def _relations(session: Session, user: User | None) -> dict[int, list[str]]:
    relations: dict[int, list[str]] = {}
    if user is not None:
        for row in session.scalars(select(UserClubRelation).where(UserClubRelation.user_id == user.id).order_by(UserClubRelation.id)):
            relations.setdefault(row.team_id, []).append(row.relation_type.value)
    return relations


@app.get("/matches/upcoming")
def upcoming_matches(session: SessionDep, user: Annotated[User | None, Depends(optional_user)]):
    # Only complete scores are ranked; don't fabricate scores for incomplete data.
    home, away = aliased(Team), aliased(Team)
    statement = (select(Match, MatchFeature, home, away).join(MatchFeature, MatchFeature.match_id == Match.id)
                 .join(home, home.id == Match.home_team_id).join(away, away.id == Match.away_team_id)
                 .where(Match.kickoff_at > datetime.now(timezone.utc), Match.status.in_(("SCHEDULED", "TIMED")),
                        *(getattr(MatchFeature, field).is_not(None) for field in _REQUIRED_SCORE_FIELDS))
                 .order_by(MatchFeature.coolness.desc(), Match.kickoff_at, Match.id))
    relations = _relations(session, user)
    boosts = load("personalization.yaml")["boosts"] if relations else None
    results = [_match_result(*row, relations, boosts) for row in session.execute(statement)]
    if relations:
        results.sort(key=lambda item: -item["personal_score"])  # stable: ties keep universal order
    return results


@app.get("/matches/{match_id}")
def match_detail(match_id: int, session: SessionDep, user: Annotated[User | None, Depends(optional_user)]):
    match = session.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")
    home, away = session.get(Team, match.home_team_id), session.get(Team, match.away_team_id)
    if home is None or away is None:
        raise HTTPException(status_code=500, detail="Match references missing teams")
    feature = session.scalar(select(MatchFeature).where(MatchFeature.match_id == match_id))
    relations = _relations(session, user)
    boosts = load("personalization.yaml")["boosts"] if relations else None
    return _match_result(match, feature, home, away, relations, boosts)
