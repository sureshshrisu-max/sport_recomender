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
    local_config = {**config, "zones": {"title": 1}}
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
    reasons = why_watch(features, weights, 0.6, team_stakes=[{"team": "Fixture A", "value": 0.9, "zone": "title", "gap": 3}], rivalry_name="Fixture derby")
    assert reasons == ["Fixture A are 3 points from title, so this result matters.", "Fixture derby, one of the bigger fixtures in the league."]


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
