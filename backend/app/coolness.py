"""Rule-based, untuned coolness calculation. Inputs are historical fixture data, not predictions."""

from dataclasses import dataclass
from math import isclose

FEATURES = ("stakes", "rivalry", "attacking", "closeness", "form", "quality", "underdog")


class MissingData(ValueError):
    """A score cannot be calculated without the required input."""


@dataclass(frozen=True)
class TeamStats:
    name: str
    rank: int
    played: int
    points: int
    goals_for: int
    goals_against: int
    last_points: int | None
    prior_ppg: float | None = None
    promoted: bool = False
    # Goals scored plus conceded per game last season. Used only when the team
    # has played no games this season (see goals_per_game); for a promoted team
    # the scoring service passes the previous season's league average instead.
    prior_goals_per_game: float | None = None


def ppg(team: TeamStats, promoted_prior: float) -> tuple[float, bool]:
    if team.played >= 5:
        return team.points / team.played, False
    prior = promoted_prior if team.promoted else team.prior_ppg
    if prior is None:
        raise MissingData(f"Missing previous-season PPG for {team.name}")
    return (team.points + (5 - team.played) * prior) / 5, team.promoted or team.played == 0


def goals_per_game(team: TeamStats) -> tuple[float, bool]:
    """Goals involved in per game; played=0 falls back to the prior season.

    Section 6 of the specification defines priors for points per game and the
    neutral form default, but is silent on goals. Without this fallback a team
    that has not played yet could never be scored, so its previous-season
    goals rate is used and flagged as a default (the scoring service supplies
    the league average for promoted teams, which have no top-flight prior).
    """
    if team.played > 0:
        return (team.goals_for + team.goals_against) / team.played, False
    if team.prior_goals_per_game is None:
        raise MissingData(f"Goals per game unavailable for a team with no matches: {team.name}")
    return team.prior_goals_per_game, True


def form(team: TeamStats) -> tuple[float, bool]:
    if team.played == 0:
        return 0.5, True
    if team.last_points is None:
        raise MissingData(f"Missing recent results for {team.name}")
    return team.last_points / (3 * min(5, team.played)), False


def team_stake(team: TeamStats, table: list[TeamStats], config: dict) -> tuple[float, str | None, int | None]:
    remaining = config["total_games"] - team.played
    if remaining <= 0:
        return 0.0, None, None
    # Largest realistic points swing per remaining game against a rival; 3.0 is the mathematical maximum.
    reach = config.get("stake_reach", 3.0) * remaining
    by_rank = {entry.rank: entry for entry in table}
    result = (0.0, None, None)
    for zone, cutoff in config["zones"].items():
        reference = by_rank.get(cutoff + 1 if team.rank <= cutoff else cutoff)
        if reference is None:
            raise MissingData(f"Missing standings rank for {zone}")
        gap = team.points - reference.points if team.rank <= cutoff else reference.points - team.points
        if gap < 0:
            raise MissingData("Standings ranks and points are inconsistent")
        if gap <= reach:
            value = (1 - gap / (reach + 3)) * (0.5 + 0.5 * team.played / config["total_games"])
            if value > result[0]:
                result = (value, zone, gap)
    return result


def score_features(features: dict[str, float], weights: dict[str, float]) -> dict[str, float]:
    if set(weights) != set(FEATURES) or not isclose(sum(weights.values()), 1.0, abs_tol=1e-9):
        raise ValueError("Weights must contain all features and sum to one")
    if any(not 0 <= features[name] <= 1 for name in FEATURES):
        raise ValueError("Features must be between zero and one")
    def group(names):
        return 100 * sum(weights[name] * features[name] for name in names) / sum(weights[name] for name in names)
    return {
        "coolness": 100 * sum(weights[name] * features[name] for name in FEATURES),
        "entertainment": group(("attacking", "form", "quality", "closeness")),
        "story": group(("stakes", "rivalry", "underdog")),
    }


def calculate(a: TeamStats, b: TeamStats, table: list[TeamStats], config: dict, rivalry: float = 0.0) -> dict:
    if len(table) < 2 or len({team.rank for team in table}) != len(table):
        raise MissingData("Standings are incomplete or contain duplicate ranks")
    ap, ad = ppg(a, config["promoted_prior_ppg"])
    bp, bd = ppg(b, config["promoted_prior_ppg"])
    af, afd = form(a)
    bf, bfd = form(b)
    ag, agd = goals_per_game(a)
    bg, bgd = goals_per_game(b)
    all_ppgs = [ppg(t, config["promoted_prior_ppg"]) for t in table]
    maximum = max(value for value, _ in all_ppgs)
    if maximum == 0:
        raise MissingData("League maximum PPG is zero")
    astake = team_stake(a, table, config)
    bstake = team_stake(b, table, config)
    lower_form, lower_default = (af, afd) if a.rank > b.rank else (bf, bfd)
    features = {
        "stakes": 0.6 * max(astake[0], bstake[0]) + 0.4 * min(astake[0], bstake[0]),
        "rivalry": rivalry,
        "attacking": min(1.0, (ag + bg) / 2 / config["goals_cap"]),
        "closeness": 1 - abs(ap - bp) / 3,
        "form": (af + bf) / 2,
        "quality": (ap + bp) / 2 / maximum,
        "underdog": abs(a.rank - b.rank) / (len(table) - 1) * lower_form,
    }
    defaults = {"attacking": agd or bgd, "closeness": ad or bd, "quality": ad or bd or any(default for _, default in all_ppgs), "form": afd or bfd, "underdog": lower_default}
    # Claims about "both teams" are only true if each team passes on its own,
    # on current-season evidence (a prior-season fallback is not "this season").
    threshold = config.get("reason_threshold", 0.6)
    both = set()
    if not (agd or bgd) and all(rate >= config["goals_cap"] * threshold for rate in (ag, bg)):
        both.add("attacking")
    if not (afd or bfd) and min(af, bf) >= threshold:
        both.add("form")
    if not (ad or bd) and min(ap, bp) / maximum >= threshold:
        both.add("quality")
    return {"features": features, "both": both, "used_default": [name for name in FEATURES if defaults.get(name, False)], "stakes": {a.name: astake, b.name: bstake}, **score_features(features, config["weights"])}


_BOTH_REASONS = {
    "attacking": "Both sides have been involved in a lot of goals this season.",
    "form": "Both teams have taken a good number of points from their last matches.",
    "quality": "Both teams are among the stronger sides in the league this season.",
}
_ZONE_LABELS = {"title": "the title", "top4": "the top four", "europe": "a European place", "relegation": "the relegation zone"}


def _stakes_reason(item: dict) -> str | None:
    """Describe a team's position relative to a zone line; needs team, zone, gap and inside."""
    team, zone, gap, inside = item.get("team"), item.get("zone"), item.get("gap"), item.get("inside")
    if not team or zone is None or gap is None or inside is None:
        return None
    label = _ZONE_LABELS.get(zone, zone)
    points = f"{gap} point{'s' if gap != 1 else ''}"
    if gap == 0:
        return f"{team} are level on points with the line for {label}, so this result matters."
    if inside and zone == "title":
        return f"{team} lead the title race by {points}, so this result matters."
    if inside:
        return f"{team} are {points} clear of falling out of {label}, so this result matters." if zone != "relegation" else f"{team} are {points} above the relegation zone, so this result matters."
    return f"{team} are {points} off {label}, so this result matters."


def why_watch(features: dict[str, float], weights: dict[str, float], threshold: float, *,
              team_stakes: list[dict] | None = None, rivalry_name: str | None = None,
              lower_team: str | None = None, higher_team: str | None = None,
              both: set[str] = frozenset()) -> list[str]:
    """Render only the top two contributions; omit claims not supported by the inputs.

    A combined average does not prove a statement about both individual teams, so
    those templates render only for features listed in `both`.
    """
    score_features(features, weights)  # Validate feature and weight inputs consistently.
    ranked = sorted(FEATURES, key=lambda name: -weights[name] * features[name])[:2]
    reasons = []
    for name in ranked:
        if features[name] < threshold:
            continue
        if name in _BOTH_REASONS and name in both:
            reasons.append(_BOTH_REASONS[name])
        elif name == "stakes" and team_stakes:
            best = max(team_stakes, key=lambda item: item["value"])
            text = _stakes_reason(best)
            if text:
                reasons.append(text)
        elif name == "rivalry" and rivalry_name:
            # Only a major derby warrants the spec's "bigger fixtures" claim.
            if features[name] == 1.0:
                reasons.append(f"{rivalry_name}, one of the bigger fixtures in the league.")
        elif name == "closeness":
            reasons.append("The two teams are close on points per game.")
        elif name == "underdog" and lower_team and higher_team:
            reasons.append(f"{lower_team} are well below {higher_team} in the table but in decent form.")
    return reasons


def rivalry_lookup(team_a: str, team_b: str, entries: list[dict]) -> tuple[float, str | None]:
    """Symmetric lookup in a curated list. Entries must be sourced in YAML comments."""
    wanted = frozenset((team_a.casefold(), team_b.casefold()))
    seen = set()
    found = (0.0, None)
    for entry in entries:
        teams = entry.get("teams")
        value = entry.get("value")
        name = entry.get("name")
        if not isinstance(teams, list) or len(teams) != 2 or not all(isinstance(team, str) and team.strip() for team in teams) or value not in (0.5, 1.0) or not isinstance(name, str) or not name.strip():
            raise ValueError("Invalid rivalry entry")
        pair = frozenset(team.casefold() for team in teams)
        if len(pair) != 2 or pair in seen:
            raise ValueError("Duplicate or invalid rivalry pair")
        seen.add(pair)
        if pair == wanted:
            found = (float(value), name)
    return found
