"""Audit tests for sections 6, 7 and 10 of docs/coolness-v0.md.

Each test names the specification clause it pins down. Section 10 items that
already had coverage in test_coolness.py (weights sum, the 0.795 stakes check,
the composite example, symmetry) are not repeated here; see docs/spec-audit.md
for the full clause-by-clause map, including the two places where the literal
spec wording cannot be encoded as written.
"""

from pathlib import Path

import pytest
import yaml

from app.coolness import FEATURES, MissingData, TeamStats, calculate, form, goals_per_game, ppg, score_features, team_stake, why_watch


@pytest.fixture
def config():
    return yaml.safe_load((Path(__file__).resolve().parents[2] / "config/coolness_weights.yaml").read_text())


def team(name="Fixture", rank=1, played=10, points=20, goals_for=15, goals_against=10, last_points=12,
         prior_ppg=None, promoted=False, prior_goals_per_game=None):
    return TeamStats(name, rank, played, points, goals_for, goals_against, last_points,
                     prior_ppg=prior_ppg, promoted=promoted, prior_goals_per_game=prior_goals_per_game)


# -- Section 6: early season and missing data -------------------------------


def test_section6_ppg_blends_towards_prior_below_five_games(config):
    two_played = team(played=2, points=4, prior_ppg=1.0)  # current ppg is 2.0
    assert ppg(two_played, config["promoted_prior_ppg"]) == (pytest.approx(1.4), False)
    settled = team(played=10, points=25, prior_ppg=0.0)
    assert ppg(settled, config["promoted_prior_ppg"]) == (2.5, False)  # Prior ignored from 5 games on.


def test_section6_zero_played_uses_prior_entirely(config):
    new = team(played=0, points=0, prior_ppg=1.2)
    assert ppg(new, config["promoted_prior_ppg"]) == (1.2, True)
    assert form(new) == (0.5, True)  # Neutral form default, flagged.


def test_section6_promoted_team_uses_configured_prior(config):
    promoted = team(played=2, points=3, prior_ppg=None, promoted=True)
    assert ppg(promoted, config["promoted_prior_ppg"]) == (pytest.approx(1.2), True)


def test_section6_missing_prior_is_missing_data_not_a_default(config):
    unknown = team(played=2, points=3, prior_ppg=None)
    with pytest.raises(MissingData, match="Missing previous-season PPG"):
        ppg(unknown, config["promoted_prior_ppg"])


def test_section6_zero_played_attacking_uses_prior_goals_and_flags_default(config):
    unplayed = team("New", rank=1, played=0, points=0, goals_for=0, goals_against=0, last_points=None,
                    prior_ppg=1.5, prior_goals_per_game=3.0)
    played_side = team("Settled", rank=2, played=10, points=0, goals_for=20, goals_against=10, last_points=12)
    assert goals_per_game(unplayed) == (3.0, True)
    local = {**config, "zones": {"title": 1}}
    result = calculate(unplayed, played_side, [unplayed, played_side], local)
    assert result["features"]["attacking"] == pytest.approx(0.75)  # Both rates are 3.0, cap is 4.0.
    assert {"attacking", "form", "closeness", "quality"} <= set(result["used_default"])
    # A prior-based rate is not evidence about "this season", so no both-claim.
    assert "attacking" not in result["both"]


def test_section6_zero_played_without_prior_goals_stays_unscored(config):
    unplayed = team("New", rank=1, played=0, points=0, goals_for=0, goals_against=0, last_points=None, prior_ppg=1.5)
    other = team("Other", rank=2)
    with pytest.raises(MissingData, match="Goals per game unavailable for a team with no matches"):
        calculate(unplayed, other, [unplayed, other], config)


# -- Section 7: why-watch text ----------------------------------------------


def test_section7_only_the_top_two_contributions_are_rendered(config):
    weights = config["weights"]
    features = {name: 0.0 for name in FEATURES} | {"stakes": 0.9, "rivalry": 1.0, "closeness": 0.85}
    reasons = why_watch(features, weights, 0.6,
                        team_stakes=[{"team": "A", "value": 0.9, "zone": "title", "gap": 3, "inside": True}],
                        rivalry_name="Fixture derby")
    assert reasons == [
        "A lead the title race by 3 points, so this result matters.",
        "Fixture derby, one of the bigger fixtures in the league.",
    ]  # Closeness passes the threshold but is third, so it is not rendered.


def test_section7_threshold_is_inclusive(config):
    weights = config["weights"]
    at = {name: 0.0 for name in FEATURES} | {"closeness": 0.6}
    assert why_watch(at, weights, 0.6) == ["The two teams are close on points per game."]
    below = {name: 0.0 for name in FEATURES} | {"closeness": 0.59}
    assert why_watch(below, weights, 0.6) == []


def test_section7_notable_rivalry_makes_no_big_fixture_claim(config):
    weights = config["weights"]
    features = {name: 0.0 for name in FEATURES} | {"rivalry": 0.5}
    assert why_watch(features, weights, 0.4, rivalry_name="Regional fixture") == []


def test_section7_both_sides_claim_needs_both_flag(config):
    weights = config["weights"]
    features = {name: 0.0 for name in FEATURES} | {"attacking": 1.0}
    assert why_watch(features, weights, 0.6, both={"attacking"}) == [
        "Both sides have been involved in a lot of goals this season."
    ]


# -- Section 10: tests --------------------------------------------------------


def test_section10_weights_must_sum_to_one(config):
    features = {name: 0.5 for name in FEATURES}
    with pytest.raises(ValueError, match="sum to one"):
        score_features(features, {**config["weights"], "stakes": 0.9})
    with pytest.raises(ValueError, match="sum to one"):
        score_features(features, {name: w for name, w in config["weights"].items() if name != "stakes"})


def test_section10_feature_boundaries(config):
    assert score_features({name: 0.0 for name in FEATURES}, config["weights"])["coolness"] == 0
    assert score_features({name: 1.0 for name in FEATURES}, config["weights"])["coolness"] == 100
    with pytest.raises(ValueError, match="between zero and one"):
        score_features({name: 0.0 for name in FEATURES} | {"form": 1.1}, config["weights"])


def test_section10_zero_games_remaining_has_zero_stake(config):
    table = [team(f"T{i}", rank=i, played=38, points=90 - 2 * i, goals_for=60, goals_against=30, last_points=15) for i in range(1, 21)]
    assert team_stake(table[16], table, config) == (0.0, None, None)
    result = calculate(table[16], table[17], table, config)
    assert result["features"]["stakes"] == 0
    assert all(0 <= value <= 1 for value in result["features"].values())


def test_section10_equal_teams_are_close_with_no_underdog_edge(config):
    table = [team(f"T{i}", rank=i, played=20, points=30, goals_for=30, goals_against=20, last_points=8) for i in range(1, 21)]
    result = calculate(table[0], table[1], table, config)
    assert result["features"]["closeness"] == 1.0
    assert result["features"]["underdog"] == pytest.approx((1 / 19) * (8 / 15))  # Rank gap of 1 in 20.
    assert all(0 <= value <= 1 for value in result["features"].values())


def test_section10_duplicate_ranks_are_rejected_not_scored(config):
    # The spec's rank-gap-0 edge cannot occur between two distinct teams; the
    # table check rejects it as inconsistent standings instead of scoring it.
    a, same_rank = team("A", rank=1), team("B", rank=1)
    with pytest.raises(MissingData, match="duplicate ranks"):
        calculate(a, same_rank, [a, same_rank], config)


def test_section10_late_relegation_match_outranks_early_mismatch(config):
    points = [80, 77, 74, 71, 68, 65, 62, 59, 56, 53, 50, 47, 44, 41, 38, 35, 25, 24, 10, 9]
    late = [team(f"L{i}", rank=i, played=35, points=points[i - 1], goals_for=55, goals_against=35, last_points=12) for i in range(1, 21)]
    late_result = calculate(late[16], late[17], late, config)  # 17th vs 18th, one point apart.
    early = [
        team(f"E{i}", rank=i, played=2, points=6 if i == 1 else 0, goals_for=2, goals_against=1,
             last_points=6 if i == 1 else 0, prior_ppg=2.4 if i == 1 else 0.8, prior_goals_per_game=2.0)
        for i in range(1, 21)
    ]
    early_result = calculate(early[0], early[19], early, config)  # Leader vs bottom, huge prior gap.
    assert late_result["features"]["stakes"] > early_result["features"]["stakes"]
    assert late_result["coolness"] > early_result["coolness"]
