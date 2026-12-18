from pathlib import Path

import pytest
import yaml

from app.coolness import MissingData, TeamStats, calculate, form, ppg, score_features, team_stake


@pytest.fixture
def config():
    return yaml.safe_load((Path(__file__).resolve().parents[2] / "config/coolness_weights.yaml").read_text())


def test_weights_and_composite(config):
    features = dict(zip(("stakes", "rivalry", "attacking", "closeness", "form", "quality", "underdog"), (0.8, 1.0, 0.7, 0.9, 0.6, 0.8, 0.1)))
    result = score_features(features, config["weights"])
    assert result == pytest.approx({"coolness": 74, "entertainment": 76, "story": 72})
    assert sum(config["weights"].values()) == pytest.approx(1)


def test_stakes_worked_example(config):
    team = TeamStats("Fixture", 1, 30, 70, 60, 30, 9)
    line = TeamStats("Line", 2, 30, 67, 50, 30, 8)
    local_config = {**config, "zones": {"title": 1}, "stake_reach": 3.0}
    stake, zone, gap = team_stake(team, [team, line], local_config)
    assert stake == pytest.approx(0.7953216374)
    assert (zone, gap) == ("title", 3)


def test_early_defaults(config):
    promoted = TeamStats("Fixture", 1, 0, 0, 0, 0, None, promoted=True)
    assert ppg(promoted, config["promoted_prior_ppg"]) == (1.0, True)
    assert form(promoted) == (0.5, True)
    with pytest.raises(MissingData, match="Goals per game"):
        calculate(promoted, promoted, [promoted, TeamStats("Other", 2, 0, 0, 0, 0, None, promoted=True)], config)


def test_symmetry_and_range(config):
    table = [TeamStats(f"Fixture {i}", i, 30, 70 - i * 2, 50, 30, 8) for i in range(1, 21)]
    a, b = table[0], table[-1]
    left, right = calculate(a, b, table, config), calculate(b, a, table, config)
    assert left["features"] == right["features"]
    assert left["coolness"] == right["coolness"]
    assert all(0 <= value <= 1 for value in left["features"].values())


def test_why_watch_uses_top_two_and_threshold(config):
    from app.coolness import why_watch

    weights = config["weights"]
    low = {name: 0.1 for name in weights}
    assert why_watch(low, weights, config["reason_threshold"]) == []
    features = {**low, "stakes": 0.8, "rivalry": 1.0, "closeness": 0.9}
    reasons = why_watch(features, weights, 0.6, team_stakes=[{"team": "Fixture A", "value": 0.9, "zone": "title", "gap": 3, "inside": True}], rivalry_name="Fixture derby")
    assert reasons == ["Fixture A lead the title race by 3 points, so this result matters.", "Fixture derby, one of the bigger fixtures in the league."]


def test_why_watch_does_not_invent_claims(config):
    from app.coolness import why_watch

    weights = config["weights"]
    features = dict.fromkeys(weights, 0.0)
    features.update({"attacking": 1.0, "quality": 1.0})
    assert why_watch(features, weights, 0.6) == []


def test_rivalry_lookup_symmetric_and_rejects_duplicates():
    from app.coolness import rivalry_lookup

    entries = [{"teams": ["Fixture A", "Fixture B"], "value": 1.0, "name": "Fixture derby"}]
    assert rivalry_lookup("Fixture A", "Fixture B", entries) == (1.0, "Fixture derby")
    assert rivalry_lookup("Fixture B", "Fixture A", entries) == (1.0, "Fixture derby")
    assert rivalry_lookup("Fixture A", "Fixture C", entries) == (0.0, None)
    with pytest.raises(ValueError, match="Duplicate"):
        rivalry_lookup("Fixture A", "Fixture B", entries + [{"teams": ["Fixture B", "Fixture A"], "value": 0.5, "name": "Duplicate"}])


def test_stake_reach_limits_distant_zones(config):
    leader = TeamStats("Leader", 1, 10, 30, 20, 5, 12)
    far = TeamStats("Far", 2, 10, -15, 5, 20, 3)  # synthetic 45-point gap, 28 games left
    local = {**config, "zones": {"title": 1}}
    assert team_stake(far, [leader, far], {**local, "stake_reach": 3.0})[1] == "title"
    assert team_stake(far, [leader, far], {**local, "stake_reach": 1.5}) == (0.0, None, None)
    near = TeamStats("Near", 2, 10, 25, 15, 8, 9)
    stake, zone, gap = team_stake(near, [leader, near], {**local, "stake_reach": 1.5})
    assert (zone, gap) == ("title", 5) and 0.5 < stake < 0.6


def test_stakes_reason_wording():
    from app.coolness import why_watch, FEATURES
    weights = {name: 1 / 7 for name in FEATURES}
    features = {name: 0.0 for name in FEATURES} | {"stakes": 1.0}
    def reason(**item):
        return why_watch(features, weights, 0.6, team_stakes=[{"team": "A", "value": 1.0, **item}])
    assert reason(zone="relegation", gap=2, inside=True) == ["A are 2 points above the relegation zone, so this result matters."]
    assert reason(zone="top4", gap=1, inside=False) == ["A are 1 point off the top four, so this result matters."]
    assert reason(zone="europe", gap=0, inside=False)[0].startswith("A are level on points")
    assert reason(zone="top4", gap=1) == []  # direction unknown: no claim
