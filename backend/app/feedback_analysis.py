"""Descriptive correlations only; no model fitting or claims of causality."""

from math import sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coolness import FEATURES
from app.models import MatchFeedback


def correlation(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    mean_x = sum(x for x, _ in pairs) / len(pairs)
    mean_y = sum(y for _, y in pairs) / len(pairs)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    denominator = sqrt(sum((x - mean_x) ** 2 for x, _ in pairs) * sum((y - mean_y) ** 2 for _, y in pairs))
    return numerator / denominator if denominator else None


def feedback_correlations(session: Session) -> list[dict]:
    """Exclude missing snapshots/ratings and feature-level defaults; report sample sizes."""
    rows = session.scalars(select(MatchFeedback).where(MatchFeedback.watched.is_(True), MatchFeedback.rating.is_not(None), MatchFeedback.score_snapshot.is_not(None))).all()
    result = []
    for name in (*FEATURES, "coolness"):
        pairs = []
        for row in rows:
            snapshot = row.score_snapshot
            if not isinstance(snapshot, dict):
                continue
            defaults = snapshot.get("used_default")
            if not isinstance(defaults, list):
                continue
            # Overall score depends on every feature, so exclude any default.
            if (name == "coolness" and defaults) or name in defaults:
                continue
            features = snapshot.get("features")
            if not isinstance(features, dict):
                continue
            value = snapshot.get("coolness") if name == "coolness" else features.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                pairs.append((float(value), float(row.rating)))
        result.append({"feature": name, "n": len(pairs), "correlation": correlation(pairs)})
    return result
