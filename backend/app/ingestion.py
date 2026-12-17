"""Explicit refresh of documented competition resources; no scheduler yet."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Competition, Match, MatchFeature, RawResponseCache, StandingsSnapshot, Team
from app.providers.football_data import FootballDataProvider


def refresh_competition(session: Session, provider: FootballDataProvider, code: str) -> dict[str, int]:
    """Fetch before writing; atomically store one refresh or roll it all back.

    This does not rescore matches and must not be scheduled until rate limiting,
    cache retention, and score invalidation have been designed.
    """
    teams_data = provider.get_teams(code)
    standings_data = provider.get_standings(code)
    matches_data = provider.get_fixtures(code)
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
        if session.scalar(select(MatchFeature.id).join(Match, MatchFeature.match_id == Match.id).where(Match.competition_id == competition.id, MatchFeature.coolness.is_not(None)).limit(1)) is not None:
            raise ValueError("Refresh blocked: existing scores need invalidation or recomputation")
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
        total = [s for s in standings_data["standings"] if s["type"] == "TOTAL"]
        if len(total) != 1 or not total[0]["table"]:
            raise ValueError("Expected one nonempty TOTAL standings table")
        for row in total[0]["table"]:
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
            score = (item.get("score") or {}).get("fullTime") or {}
            match.home_goals, match.away_goals = score.get("home"), score.get("away")
        for resource, payload in (("teams", teams_data), ("standings", standings_data), ("matches", matches_data)):
            session.add(RawResponseCache(competition_code=code, resource=resource, fetched_at=timestamp, payload=payload))
        session.commit()
    except Exception:
        session.rollback()
        raise
    return {"teams": len(teams), "standings": len(total[0]["table"]), "matches_received": len(matches_data["matches"])}
