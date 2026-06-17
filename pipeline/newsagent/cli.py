"""Orchestration entrypoint for the AI news engine.

Usage:
    python -m newsagent.cli init-db
    python -m newsagent.cli run-once
    python -m newsagent.cli scheduler

``run-once`` and ``scheduler`` import the crawl/cluster/graph modules lazily so
that ``init-db`` keeps working even if those modules have import-time issues.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("newsagent.cli")


def cmd_init_db() -> int:
    """Create tables, then populate the source registry via AI discovery."""
    from newsagent.db.session import init_db

    logger.info("Initializing database schema…")
    init_db()
    cmd_discover()
    cmd_seed_prompts()
    logger.info("init-db complete.")
    return 0


def cmd_seed_prompts() -> int:
    """Push the pipeline's prompts into Langfuse Prompt Management (idempotent)."""
    try:
        from newsagent.observability.prompts import seed_prompts

        n = seed_prompts()
        logger.info("seed-prompts: %d prompt(s) created.", n)
    except Exception:
        logger.exception("seed-prompts failed")
    return 0


def cmd_discover(max_sources: int = 12) -> int:
    """Let the LLM choose news outlets; validate + register their live feeds.

    Falls back to the static seed list only if discovery yields nothing (e.g.
    the LLM endpoint is unreachable), so the system is never left with zero
    sources.
    """
    from newsagent.db.session import session_scope
    from sqlalchemy import select
    from newsagent.db.models import Source

    with session_scope() as db:
        already = db.scalar(select(Source.id).limit(1))
    if already is not None:
        logger.info("sources already present; skipping discovery")
        return 0

    logger.info("Discovering news sources via AI…")
    try:
        from newsagent.discover import discover_sources

        new_ids = discover_sources(max_sources=max_sources)
    except Exception:
        logger.exception("AI discovery failed")
        new_ids = []

    if not new_ids:
        logger.warning("AI discovery produced no sources; using static fallback seed list.")
        from newsagent.seeds import seed_sources

        seed_sources()
    return 0


def run_once() -> dict[str, int]:
    """Crawl → cluster → synthesize each ready story. Returns a counts summary."""
    # Lazy imports: keep init-db usable even if these modules fail to import.
    from newsagent.cluster.clusterer import cluster_recent
    from newsagent.crawl.crawler import crawl_all
    from newsagent.graph import run_story

    # 1a. RSS crawl (curated/auto-discovered feeds)
    logger.info("Crawling RSS sources…")
    new_doc_ids: list[int] = []
    try:
        new_doc_ids = crawl_all()
    except Exception:
        logger.exception("crawl_all failed; continuing")
    logger.info("Crawled %d new source document(s).", len(new_doc_ids))

    # 1b. Search-driven discovery (trending topics → SearXNG → evaluate → ingest)
    logger.info("Discovering via trending + SearXNG…")
    search_doc_ids: list[int] = []
    try:
        from newsagent.search.searcher import discover_and_ingest

        search_doc_ids = discover_and_ingest()
    except Exception:
        logger.exception("discover_and_ingest failed; continuing")
    logger.info("Search ingested %d new source document(s).", len(search_doc_ids))
    new_doc_ids = list(new_doc_ids) + list(search_doc_ids)

    logger.info("Clustering recent documents into stories…")
    cluster_recent()

    # Synthesize ALL draft stories that don't yet have a Post — this picks up
    # both freshly-clustered stories and any orphaned by an interrupted run.
    from sqlalchemy import select
    from newsagent.db.models import Post, Story, StoryStatus
    from newsagent.db.session import session_scope

    with session_scope() as db:
        # Any story without a PUBLISHED post is pending — this retries stories that
        # were held last cycle (e.g. a transient judge timeout), since run_story is
        # idempotent (it reuses the story's single Post).
        published_story_ids = select(Post.story_id).where(Post.published_at.isnot(None))
        story_ids = list(
            db.scalars(
                select(Story.id)
                .where(Story.status != StoryStatus.published)
                .where(Story.id.notin_(published_story_ids))
                .order_by(Story.source_count.desc(), Story.created_at.desc())
            ).all()
        )
    logger.info("%d story(ies) pending synthesis.", len(story_ids))

    # Synthesize concurrently — the LLM endpoint dominates wall-clock, so running
    # several stories in parallel fills the feed far faster. Each run_story uses
    # its own DB sessions (session_scope), so threads don't share session state.
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from newsagent.config import settings as _settings

    workers = max(1, _settings.synth_concurrency)
    published = 0
    held = 0

    def _synthesize(sid: int) -> tuple[int, int | None]:
        return sid, run_story(sid)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_synthesize, sid) for sid in story_ids]
        for fut in as_completed(futures):
            try:
                sid, post_id = fut.result()
            except Exception:
                logger.exception("run_story raised")
                held += 1
                continue
            if post_id is not None:
                published += 1
                logger.info("Story %s → published post %s.", sid, post_id)
            else:
                held += 1
                logger.info("Story %s held as draft (failed eval gate).", sid)

    summary = {
        "new_documents": len(new_doc_ids),
        "stories_ready": len(story_ids),
        "published": published,
        "held": held,
    }
    logger.info(
        "run-once summary: %d new docs, %d stories, %d published, %d held.",
        summary["new_documents"],
        summary["stories_ready"],
        summary["published"],
        summary["held"],
    )
    return summary


def cmd_run_once() -> int:
    run_once()
    return 0


def cmd_scheduler() -> int:
    """Loop run-once forever, sleeping between cycles."""
    from newsagent.config import settings

    interval = max(1, settings.scheduler_interval_minutes) * 60
    logger.info("Scheduler starting (interval=%d min).", settings.scheduler_interval_minutes)
    cycle = 0
    try:
        while True:
            cycle += 1
            logger.info("=== Scheduler cycle %d starting ===", cycle)
            try:
                run_once()
            except Exception:
                logger.exception("Scheduler cycle %d failed; continuing.", cycle)
            logger.info("=== Scheduler cycle %d done; sleeping %ds ===", cycle, interval)
            time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by KeyboardInterrupt.")
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="newsagent.cli", description="AI news engine orchestrator")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="Create tables and discover sources")
    sub.add_parser("discover", help="AI-discover and register news sources")
    sub.add_parser("seed-prompts", help="Push prompts into Langfuse Prompt Management")
    sub.add_parser("run-once", help="Crawl → cluster → synthesize once")
    sub.add_parser("scheduler", help="Run run-once on a fixed interval")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init-db":
        return cmd_init_db()
    if args.command == "discover":
        return cmd_discover()
    if args.command == "seed-prompts":
        return cmd_seed_prompts()
    if args.command == "run-once":
        return cmd_run_once()
    if args.command == "scheduler":
        return cmd_scheduler()
    return 1


if __name__ == "__main__":
    sys.exit(main())
