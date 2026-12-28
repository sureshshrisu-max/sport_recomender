"""Persist scores from database data; callers manage transaction boundaries.

Only data from the latest standings refresh and its matching responses is used.
Teams with fewer than 5 games need the previous season's table; without it they
are left unscored. A team that has not played yet is scored from its prior:
prior-season points per game (the promoted prior if it was not in the previous
table), prior-season goals per game (the previous league average for promoted
teams), and the neutral form default — all flagged in ``used_default``.
"""

from dataclasses import replace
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


def _prior_stats(payload: dict) -> tuple[dict[int, float], dict[int, float], float | None]:
    """Previous-season (points per game, goals per game) by provider team id.

    A team absent from the table was promoted. The third value is the league
    average goals per game across that table, used as the goals fallback for
    promoted teams that have not played yet (they have no top-flight prior).
    """
    try:
        table = next(s["table"] for s in payload["standings"] if s["type"] == "TOTAL")
        ppg = {row["team"]["id"]: row["points"] / row["playedGames"] for row in table if row["playedGames"]}
        goals = {
            row["team"]["id"]: (row["goalsFor"] + row["goalsAgainst"]) / row["playedGames"]
            for row in table
            if row["playedGames"] and row["goalsFor"] is not None and row["goalsAgainst"] is not None
        }
    except (KeyError, TypeError, StopIteration):
        return {}, {}, None
    return ppg, goals, (sum(goals.values()) / len(goals) if goals else None)


class ScoringContext:
    """Per-refresh data shared by every match in one competition.

    Loaded once so scoring N matches does not repeat the standings, the cached
    match response, team lookups, or recent-form queries N times.
    """

    def __init__(self, session: Session, competition_id: int, competition_code: str):
        self.competition_id = competition_id
        latest = session.scalar(select(func.max(StandingsSnapshot.captured_at)).where(StandingsSnapshot.competition_id == competition_id))
        if latest is None:
            raise MissingData("No standings snapshot")
        self.latest = latest
        self.rows = session.scalars(select(StandingsSnapshot).where(StandingsSnapshot.competition_id == competition_id, StandingsSnapshot.captured_at == latest)).all()
        cached = session.scalar(select(RawResponseCache).where(RawResponseCache.competition_code == competition_code, RawResponseCache.resource == "matches", RawResponseCache.fetched_at == latest))
        if cached is None or not isinstance(cached.payload.get("matches"), list):
            raise MissingData("Match response for standings snapshot is unavailable")
        self.match_ids = {item["id"] for item in cached.payload["matches"] if isinstance(item, dict) and item.get("id") is not None}
        teams = {team.id: team for team in session.scalars(select(Team).where(Team.id.in_([row.team_id for row in self.rows])))}
        previous = session.scalar(select(RawResponseCache).where(RawResponseCache.competition_code == competition_code, RawResponseCache.resource == "previous_standings", RawResponseCache.fetched_at == latest))
        prior_ppg, prior_goals, league_prior_goals = _prior_stats(previous.payload) if previous is not None else ({}, {}, None)
        self.standings_error: MissingData | None = None
        self.stats: dict[int, TeamStats] = {}
        for row in self.rows:
            team = teams.get(row.team_id)
            if team is None or any(value is None for value in (row.played, row.points, row.goals_for, row.goals_against)):
                self.standings_error = MissingData("Standings data is incomplete")
                break
            if row.played < 5 and not prior_ppg:
                self.standings_error = MissingData("Previous-season PPG is unavailable")
                break
            promoted = bool(prior_ppg) and team.provider_id not in prior_ppg
            self.stats[row.team_id] = TeamStats(team.name, row.position, row.played, row.points, row.goals_for, row.goals_against, None,
                                              prior_ppg=prior_ppg.get(team.provider_id), promoted=promoted,
                                              prior_goals_per_game=prior_goals.get(team.provider_id, league_prior_goals if promoted else None))
        self._recent: dict[int, int] = {}

    def recent_points(self, session: Session, team_id: int) -> int:
        if team_id not in self._recent:
            played = self.stats[team_id].played
            self._recent[team_id] = _recent_points(session, team_id, self.competition_id, min(5, played), self.latest, self.match_ids)
        return self._recent[team_id]


def score_match(session: Session, match_id: int, config: dict, competition_code: str, rivalries: list[dict], context: ScoringContext | None = None) -> bool:
    """Score one upcoming match, or record an unscored reason; does not commit.

    Pass a ScoringContext (one per competition per refresh) to share loaded data.
    """
    match = session.get(Match, match_id)
    if match is None:
        raise ValueError("Match does not exist")
    feature = session.scalar(select(MatchFeature).where(MatchFeature.match_id == match_id))
    try:
        if match.status not in ("SCHEDULED", "TIMED"):
            raise MissingData("Match is not scheduled")
        if context is None or context.competition_id != match.competition_id:
            context = ScoringContext(session, match.competition_id, competition_code)
        if match.provider_id not in context.match_ids:
            raise MissingData("Match is not in the snapshot's match response")
        if context.standings_error is not None:
            raise context.standings_error
        stats = [(row, context.stats[row.team_id]) for row in context.rows]
        for team_id in (match.home_team_id, match.away_team_id):
            if team_id in context.stats:
                last = context.recent_points(session, team_id)
                stats = [(row, replace(team, last_points=last) if row.team_id == team_id else team) for row, team in stats]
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
        team_stakes = [{"team": team.name, "value": result["stakes"][team.name][0], "zone": result["stakes"][team.name][1], "gap": result["stakes"][team.name][2],
                        "inside": None if result["stakes"][team.name][1] is None else team.rank <= config["zones"][result["stakes"][team.name][1]]} for team in (home, away)]
        lower, higher = (home, away) if home.rank > away.rank else (away, home)
        feature.reasons = why_watch(result["features"], config["weights"], config["reason_threshold"], team_stakes=team_stakes, rivalry_name=rivalry_name, lower_team=lower.name, higher_team=higher.name, both=result["both"])
        feature.computed_at = datetime.now(timezone.utc)
        # Existing schema identifies one row from the common captured_at group.
        feature.standings_snapshot_id = context.rows[0].id
        match.unscored_reason = None
        session.flush()
        return True
    except MissingData as exc:
        if feature is not None:
            session.delete(feature)
        match.unscored_reason = str(exc)[:500]
        session.flush()
        return False
