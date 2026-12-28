"""Refresh documented competition resources and invalidate outdated scores."""

import logging
from datetime import datetime, timezone
from urllib.error import URLError

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models import Competition, Match, MatchFeature, RawResponseCache, StandingsSnapshot, Team
from app.providers.football_data import (
    FootballDataProvider,
    validate_matches_response,
    validate_standings_response,
    validate_teams_response,
)

logger = logging.getLogger(__name__)
# Raw responses kept per competition (one set per refresh; hourly means about a day).
CACHE_KEEP = 24


def _total_table(standings_data: dict) -> list[dict]:
    total = [s for s in standings_data["standings"] if s["type"] == "TOTAL"]
    if len(total) != 1 or not total[0]["table"]:
        raise ValueError("Expected one nonempty TOTAL standings table")
    return total[0]["table"]


def _previous_standings(provider: FootballDataProvider, code: str, standings_data: dict) -> dict | None:
    """Fetch last season's table only while some team has played fewer than 5 games.

    Optional: the free tier may not allow it, in which case early matches stay unscored.
    """
    try:
        if all(row["playedGames"] >= 5 for row in _total_table(standings_data)):
            return None
        season = int(standings_data["season"]["startDate"][:4]) - 1
        data = provider.get_standings(code, season=season)
        validate_standings_response(data)
        _total_table(data)
        return data
    except (KeyError, TypeError, ValueError, URLError) as exc:
        logger.warning("Previous-season standings unavailable: %s", type(exc).__name__)
        return None


def _prune_cache(session: Session, code: str) -> None:
    kept = session.scalars(select(RawResponseCache.fetched_at).where(RawResponseCache.competition_code == code)
                           .distinct().order_by(RawResponseCache.fetched_at.desc()).limit(CACHE_KEEP)).all()
    if len(kept) == CACHE_KEEP:
        session.execute(delete(RawResponseCache).where(RawResponseCache.competition_code == code, RawResponseCache.fetched_at < kept[-1]))


def refresh_competition(session: Session, provider: FootballDataProvider, code: str, *, commit: bool = True) -> dict[str, int]:
    """Fetch before writing; atomically store one refresh or roll it all back.

    Existing scores are removed in the same transaction to avoid stale rankings.
    With commit=False the caller must commit or roll back, including rescoring.
    """
    teams_data = provider.get_teams(code)
    standings_data = provider.get_standings(code)
    matches_data = provider.get_fixtures(code)
    previous_data = _previous_standings(provider, code, standings_data)
    # Shape-check every payload (including ones from a fake/injected provider)
    # before opening the write transaction, so bad data stores nothing.
    validate_teams_response(teams_data)
    validate_standings_response(standings_data)
    validate_matches_response(matches_data)
    if previous_data is not None:
        validate_standings_response(previous_data)
    timestamp = datetime.now(timezone.utc)
    try:
        competition_data = standings_data["competition"]
        competition = session.scalar(select(Competition).where(Competition.provider_id == competition_data["id"]))
        if competition is None:
            competition = Competition(provider_id=competition_data["id"], name=competition_data["name"])
            session.add(competition)
        else:
            competition.name = competition_data["name"]
        session.flush()
        match_ids = select(Match.id).where(Match.competition_id == competition.id)
        session.execute(delete(MatchFeature).where(MatchFeature.match_id.in_(match_ids)))
        session.execute(update(Match).where(Match.competition_id == competition.id, Match.provider_id.is_not(None)).values(status=None, unscored_reason="Awaiting updated fixture data"))
        teams = {}
        for item in teams_data["teams"]:
            team = session.scalar(select(Team).where(Team.provider_id == item["id"]))
            if team is None:
                team = Team(provider_id=item["id"], name=item["name"])
                session.add(team)
                session.flush()
            else:
                team.name = item["name"]
            teams[item["id"]] = team
        table = _total_table(standings_data)
        for row in table:
            session.add(StandingsSnapshot(competition_id=competition.id, team_id=teams[row["team"]["id"]].id, captured_at=timestamp, position=row["position"], played=row["playedGames"], points=row["points"], goals_for=row["goalsFor"], goals_against=row["goalsAgainst"]))
        for item in matches_data["matches"]:
            home, away = item.get("homeTeam"), item.get("awayTeam")
            if not home or not away or home.get("id") not in teams or away.get("id") not in teams or not item.get("utcDate"):
                # Postponed/unassigned fixtures cannot be represented accurately yet.
                continue
            match = session.scalar(select(Match).where(Match.provider_id == item["id"]))
            if match is None:
                match = Match(provider_id=item["id"])
                session.add(match)
            match.competition_id = competition.id
            match.home_team_id, match.away_team_id = teams[home["id"]].id, teams[away["id"]].id
            match.kickoff_at = datetime.fromisoformat(item["utcDate"].replace("Z", "+00:00"))
            match.status = item["status"]
            match.unscored_reason = "Awaiting score after data refresh"
            score = (item.get("score") or {}).get("fullTime") or {}
            match.home_goals, match.away_goals = score.get("home"), score.get("away")
        for resource, payload in (("teams", teams_data), ("standings", standings_data), ("matches", matches_data), ("previous_standings", previous_data)):
            if payload is None:
                continue
            session.add(RawResponseCache(competition_code=code, resource=resource, fetched_at=timestamp, payload=payload))
        session.flush()
        _prune_cache(session, code)
        if commit:
            session.commit()
    except Exception:
        session.rollback()
        raise
    return {"teams": len(teams), "standings": len(table), "matches_received": len(matches_data["matches"])}
