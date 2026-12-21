"""Rank matches for one user from the clubs they chose to follow.

The universal coolness score is never changed; the personal score is separate.
"""

PHRASES = {
    "main": "{team} is your main club.",
    "secondary": "You follow {team} as a second club.",
    "discovering": "You are discovering {team}.",
    "admired": "You admire {team}.",
    "storyline": "You are following a storyline about {team}.",
    "rival": "You marked {team} as a rival.",
}


def personalize(coolness: float, teams: list[tuple[int, str]], relations: dict[int, list[str]], boosts: dict) -> tuple[float, list[str]]:
    """Return (personal score, reasons). Each team counts once, by its largest boost."""
    total, reasons = 0.0, []
    for team_id, name in teams:
        followed = relations.get(team_id)
        if not followed:
            continue
        best = max(followed, key=lambda relation: boosts[relation])
        total += boosts[best]
        reasons.append(PHRASES[best].format(team=name))
    return coolness + total, reasons
