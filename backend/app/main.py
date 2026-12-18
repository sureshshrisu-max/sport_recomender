from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.coolness import FEATURES
from app.database import get_session
from app.models import Match, MatchFeature, MatchFeedback, Team, User

app = FastAPI(title="FanForge")
_REQUIRED_SCORE_FIELDS = (*FEATURES, "coolness", "entertainment", "story", "weights_version", "used_default", "reasons", "computed_at")


class FeedbackCreate(BaseModel):
    match_id: int = Field(gt=0)
    user_id: int = Field(gt=0)
    watched: bool
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)

    @model_validator(mode="after")
    def validate_rating(self):
        if self.rating is not None and not self.watched:
            raise ValueError("A rating requires watched to be true")
        return self


class FeedbackResponse(FeedbackCreate):
    id: int


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/feedback", response_model=FeedbackResponse, status_code=201)
def create_feedback(payload: FeedbackCreate, session: Annotated[Session, Depends(get_session)]):
    # No authentication exists yet; this route is for local development only.
    if session.get(Match, payload.match_id) is None:
        raise HTTPException(status_code=404, detail="Match not found")
    if session.get(User, payload.user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    stored = session.scalar(select(MatchFeature).where(MatchFeature.match_id == payload.match_id))
    snapshot = None
    if stored is not None and all(getattr(stored, name) is not None for name in _REQUIRED_SCORE_FIELDS):
        snapshot = {"features": {name: getattr(stored, name) for name in FEATURES},
                    "coolness": stored.coolness, "entertainment": stored.entertainment,
                    "story": stored.story, "weights_version": stored.weights_version,
                    "used_default": stored.used_default, "computed_at": stored.computed_at.isoformat(),
                    "standings_snapshot_id": stored.standings_snapshot_id}
    feedback = MatchFeedback(**payload.model_dump(), score_snapshot=snapshot)
    session.add(feedback)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Feedback already exists for this user and match")
    session.refresh(feedback)
    return FeedbackResponse(id=feedback.id, **payload.model_dump())


def _match_result(match: Match, feature: MatchFeature | None, session: Session) -> dict:
    home = session.get(Team, match.home_team_id)
    away = session.get(Team, match.away_team_id)
    if home is None or away is None:
        raise HTTPException(status_code=500, detail="Match references missing teams")
    result = {"id": match.id, "competition_id": match.competition_id,
              "home_team": {"id": home.id, "name": home.name},
              "away_team": {"id": away.id, "name": away.name}, "kickoff_at": match.kickoff_at}
    if feature is None or any(getattr(feature, name) is None for name in _REQUIRED_SCORE_FIELDS):
        return {**result, "scored": False, "unscored_reason": match.unscored_reason or "Score not available"}
    return {**result, "scored": True, "coolness": feature.coolness,
            "entertainment": feature.entertainment, "story": feature.story,
            "features": {name: getattr(feature, name) for name in FEATURES},
            "weights_version": feature.weights_version, "used_default": feature.used_default,
            "why_watch": feature.reasons, "computed_at": feature.computed_at}


@app.get("/matches/upcoming")
def upcoming_matches(session: Annotated[Session, Depends(get_session)]):
    # Only complete scores are ranked; don't fabricate scores for incomplete data.
    statement = (select(Match, MatchFeature).join(MatchFeature, MatchFeature.match_id == Match.id)
                 .where(Match.kickoff_at > datetime.now(timezone.utc), Match.status.in_(("SCHEDULED", "TIMED")),
                        *(getattr(MatchFeature, field).is_not(None) for field in _REQUIRED_SCORE_FIELDS))
                 .order_by(MatchFeature.coolness.desc(), Match.kickoff_at, Match.id))
    return [_match_result(match, feature, session) for match, feature in session.execute(statement)]


@app.get("/matches/{match_id}")
def match_detail(match_id: int, session: Annotated[Session, Depends(get_session)]):
    match = session.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")
    feature = session.scalar(select(MatchFeature).where(MatchFeature.match_id == match_id))
    return _match_result(match, feature, session)
