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


def ppg(team: TeamStats, promoted_prior: float) -> tuple[float, bool]:
    if team.played >= 5:
        return team.points / team.played, False
    prior = promoted_prior if team.promoted else team.prior_ppg
    if prior is None:
        raise MissingData(f"Missing previous-season PPG for {team.name}")
    return (team.points + (5 - team.played) * prior) / 5, team.promoted or team.played == 0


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
    by_rank = {entry.rank: entry for entry in table}
    result = (0.0, None, None)
    for zone, cutoff in config["zones"].items():
        reference = by_rank.get(cutoff + 1 if team.rank <= cutoff else cutoff)
        if reference is None:
            raise MissingData(f"Missing standings rank for {zone}")
        gap = team.points - reference.points if team.rank <= cutoff else reference.points - team.points
        if gap < 0:
            raise MissingData("Standings ranks and points are inconsistent")
        if gap <= 3 * remaining:
            value = (1 - gap / (3 * remaining + 3)) * (0.5 + 0.5 * team.played / config["total_games"])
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
    if not all(team.played > 0 for team in (a, b)):
        raise MissingData("Goals per game unavailable for a team with no matches")
    ap, ad = ppg(a, config["promoted_prior_ppg"])
    bp, bd = ppg(b, config["promoted_prior_ppg"])
    af, afd = form(a)
    bf, bfd = form(b)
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
        "attacking": min(1.0, (a.goals_for / a.played + a.goals_against / a.played + b.goals_for / b.played + b.goals_against / b.played) / 2 / config["goals_cap"]),
        "closeness": 1 - abs(ap - bp) / 3,
        "form": (af + bf) / 2,
        "quality": (ap + bp) / 2 / maximum,
        "underdog": abs(a.rank - b.rank) / (len(table) - 1) * lower_form,
    }
    defaults = {"closeness": ad or bd, "quality": ad or bd or any(default for _, default in all_ppgs), "form": afd or bfd, "underdog": lower_default}
    return {"features": features, "used_default": [name for name in FEATURES if defaults.get(name, False)], "stakes": {a.name: astake, b.name: bstake}, **score_features(features, config["weights"])}


def why_watch(features: dict[str, float], weights: dict[str, float], threshold: float, *,
              team_stakes: list[dict] | None = None, rivalry_name: str | None = None,
              lower_team: str | None = None, higher_team: str | None = None) -> list[str]:
    """Render only the top two contributions; omit claims not supported by the inputs.

    A combined average does not prove a statement about both individual teams, so
    those templates are deliberately omitted until their individual claims can be
    verified against stored data.
    """
    score_features(features, weights)  # Validate feature and weight inputs consistently.
    ranked = sorted(FEATURES, key=lambda name: -weights[name] * features[name])[:2]
    reasons = []
    for name in ranked:
        if features[name] < threshold:
            continue
        if name == "stakes" and team_stakes:
            best = max(team_stakes, key=lambda item: item["value"])
            if best.get("team") and best.get("zone") is not None and best.get("gap") is not None:
                reasons.append(f'{best["team"]} are {best["gap"]} points from {best["zone"]}, so this result matters.')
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
