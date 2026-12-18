"""Single-process scheduler for ingestion and scoring (explicit opt-in)."""

import argparse
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.ingestion import refresh_competition
from app.coolness import MissingData
from app.models import Competition, Match
from app.providers.football_data import FootballDataOrg, FootballDataProvider
from app.scoring_service import ScoringContext, score_match

logger = logging.getLogger(__name__)


def refresh_and_score(session: Session, provider: FootballDataProvider, code: str, config: dict, rivalries: list[dict]) -> dict:
    """Refresh and replace scores together; rollback all writes on errors."""
    try:
        counts = refresh_competition(session, provider, code, commit=False)
        # The current refresh stores a competition identifier in its response.
        # Select the just-added rows by the freshly fetched cache entry, not name.
        from app.models import RawResponseCache
        cache = session.scalar(select(RawResponseCache).where(RawResponseCache.competition_code == code, RawResponseCache.resource == "standings").order_by(RawResponseCache.fetched_at.desc(), RawResponseCache.id.desc()).limit(1))
        competition = session.scalar(select(Competition).where(Competition.provider_id == cache.payload["competition"]["id"]))
        matches = session.scalars(select(Match).where(Match.competition_id == competition.id, Match.status.in_(("SCHEDULED", "TIMED")), Match.kickoff_at > datetime.now(timezone.utc))).all()
        try:
            context = ScoringContext(session, competition.id, code)
        except MissingData:
            context = None  # score_match records the reason for each match
        scored = sum(score_match(session, match.id, config, code, rivalries, context=context) for match in matches)
        session.commit()
        return {**counts, "scored": scored, "unscored": len(matches) - scored}
    except Exception:
        session.rollback()
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Refresh football data and calculate scores")
    parser.add_argument("--once", action="store_true", help="Run one refresh and exit instead of scheduling")
    args = parser.parse_args(argv)
    key = os.environ.get("FOOTBALL_DATA_API_KEY")
    if not key:
        raise RuntimeError("Set FOOTBALL_DATA_API_KEY in the environment")
    config_dir = Path(os.environ.get("FANFORGE_CONFIG_DIR", str(Path(__file__).resolve().parents[2] / "config")))
    with (config_dir / "coolness_weights.yaml").open() as stream:
        config = yaml.safe_load(stream)
    with (config_dir / "rivalries.yaml").open() as stream:
        rivalries = yaml.safe_load(stream)["rivalries"]
    # One process only: max_instances prevents overlap within this scheduler,
    # but is not a distributed lock. The job makes three requests per refresh.
    provider = FootballDataOrg(key)
    engine = get_engine()
    logging.basicConfig(level=logging.INFO)

    def run_refresh() -> None:
        with Session(engine) as session:
            result = refresh_and_score(session, provider, "PL", config, rivalries)
            logger.info("Refresh finished: %s", result)

    try:
        if args.once:
            run_refresh()
        else:
            scheduler = BlockingScheduler(timezone="UTC")
            scheduler.add_job(run_refresh, "interval", hours=1, max_instances=1, coalesce=True, next_run_time=datetime.now(timezone.utc))
            scheduler.start()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
