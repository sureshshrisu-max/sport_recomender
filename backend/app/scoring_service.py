"""Persist scores from database data; callers manage transaction boundaries.

Only data in the latest standings refresh and its corresponding match response is
used. Prior-season PPG is not yet ingested, so early-season teams are unscored.
"""

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.coolness import FEATURES, MissingData, TeamStats, calculate, rivalry_lookup, why_watch
from app.models import Match, MatchFeature, RawResponseCache, StandingsSnapshot, Team


def _recent_points(session: Session, team_id: int, competition_id: int, count: int, cutoff: datetime, season_match_ids: set[int]) -> int:
    if count == 0:
        return 0
    games = session.scalars(select(Match).where(
        Match.competition_id == competition_id,
        Match.status == "FINISHED",
        Match.provider_id.in_(season_match_ids),
        Match.kickoff_at < cutoff,
        or_(Match.home_team_id == team_id, Match.away_team_id == team_id),
    ).order_by(Match.kickoff_at.desc(), Match.id.desc()).limit(count)).all()
    if len(games) != count or any(game.home_goals is None or game.away_goals is None for game in games):
        raise MissingData("Not enough completed match results for recent form")
    result = 0
    for game in games:
        own, other = (game.home_goals, game.away_goals) if game.home_team_id == team_id else (game.away_goals, game.home_goals)
        result += 3 if own > other else 1 if own == other else 0
    return result


def score_match(session: Session, match_id: int, config: dict, competition_code: str, rivalries: list[dict]) -> bool:
    """Score one upcoming match, or record an unscored reason; does not commit."""
    match = session.get(Match, match_id)
    if match is None:
        raise ValueError("Match does not exist")
    feature = session.scalar(select(MatchFeature).where(MatchFeature.match_id == match_id))
    try:
        if match.status not in ("SCHEDULED", "TIMED"):
            raise MissingData("Match is not scheduled")
        latest = session.scalar(select(func.max(StandingsSnapshot.captured_at)).where(StandingsSnapshot.competition_id == match.competition_id))
        if latest is None:
            raise MissingData("No standings snapshot")
        rows = session.scalars(select(StandingsSnapshot).where(StandingsSnapshot.competition_id == match.competition_id, StandingsSnapshot.captured_at == latest)).all()
        cached = session.scalar(select(RawResponseCache).where(RawResponseCache.competition_code == competition_code, RawResponseCache.resource == "matches", RawResponseCache.fetched_at == latest))
        if cached is None or not isinstance(cached.payload.get("matches"), list):
            raise MissingData("Match response for standings snapshot is unavailable")
        ids = {item["id"] for item in cached.payload["matches"] if isinstance(item, dict) and item.get("id") is not None}
        if match.provider_id not in ids:
            raise MissingData("Match is not in the snapshot's match response")
        stats = []
        for row in rows:
            team = session.get(Team, row.team_id)
            if team is None or any(value is None for value in (row.played, row.points, row.goals_for, row.goals_against)):
                raise MissingData("Standings data is incomplete")
            # Previous-season PPG and promoted status are not stored yet.
            if row.played < 5:
                raise MissingData("Previous-season PPG is unavailable")
            last = None
            if row.team_id in (match.home_team_id, match.away_team_id):
                last = _recent_points(session, row.team_id, match.competition_id, min(5, row.played), latest, ids)
            stats.append((row, TeamStats(team.name, row.position, row.played, row.points, row.goals_for, row.goals_against, last)))
        by_id = {row.team_id: team for row, team in stats}
        if match.home_team_id not in by_id or match.away_team_id not in by_id:
            raise MissingData("Match teams are missing from standings")
        home, away = by_id[match.home_team_id], by_id[match.away_team_id]
        rivalry, rivalry_name = rivalry_lookup(home.name, away.name, rivalries)
        result = calculate(home, away, [team for _, team in stats], config, rivalry=rivalry)
        if feature is None:
            feature = MatchFeature(match_id=match.id)
            session.add(feature)
        for name in FEATURES:
            setattr(feature, name, result["features"][name])
        feature.coolness, feature.entertainment, feature.story = result["coolness"], result["entertainment"], result["story"]
        feature.weights_version = config["weights_version"]
        feature.used_default = result["used_default"]
        feature.stake_details = result["stakes"]
        team_stakes = [{"team": team.name, "value": result["stakes"][team.name][0], "zone": result["stakes"][team.name][1], "gap": result["stakes"][team.name][2]} for team in (home, away)]
        lower, higher = (home, away) if home.rank > away.rank else (away, home)
        feature.reasons = why_watch(result["features"], config["weights"], config["reason_threshold"], team_stakes=team_stakes, rivalry_name=rivalry_name, lower_team=lower.name, higher_team=higher.name)
        feature.computed_at = datetime.now(timezone.utc)
        # Existing schema identifies one row from the common captured_at group.
        feature.standings_snapshot_id = rows[0].id
        match.unscored_reason = None
        session.flush()
        return True
    except MissingData as exc:
        if feature is not None:
            session.delete(feature)
        match.unscored_reason = str(exc)[:500]
        session.flush()
        return False
