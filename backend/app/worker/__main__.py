"""Worker CLI.

    uv run python -m app.worker crawl --limit 300            # ingest up to 300 new songs
    uv run python -m app.worker crawl --limit 50 --dry-run   # only list what it would do
    uv run python -m app.worker stats                        # recompute z-score stats now
    uv run python -m app.worker evaluate                     # measure match quality (reads only)

Exit code 0 = the crawl ran (per-track failures are normal and counted) or another
crawl was already running; anything else (DB down, a bug) raises -> non-zero.
"""

import argparse
import json
import logging
import os
import sys
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.audio.clap import ClapEmbedder
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.schema_check import SchemaState, schema_state
from app.db.session import make_engine, make_session_factory
from app.ingest.pipeline import Ingestor, make_analyzer
from app.itunes.client import ItunesClient
from app.itunes.genres import CHART_GENRES
from app.similarity.evaluate import to_markdown
from app.similarity.map_store import recompute_map, safe_refresh_map
from app.similarity.stats import recompute_stats, refresh_stats_if_stale
from app.similarity.weights import weights_markdown
from app.worker import evaluate
from app.worker.clean import clean
from app.worker.crawl import CrawlReport, advisory_lock, crawl
from app.worker.evict import EvictSettings, evict
from app.worker.planner import PlanSettings

logger = logging.getLogger("app.worker")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.worker", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    c = commands.add_parser("crawl", help="read genre charts and ingest new songs")
    c.add_argument("--limit", type=int, default=50, help="max new songs this run (default 50)")
    c.add_argument("--workers", type=int, help="parallel downloads (default from settings)")
    c.add_argument("--chart-size", type=int, help="songs read per genre chart (1-200)")
    choices = ", ".join(CHART_GENRES.values())
    c.add_argument(
        "--genres",
        nargs="+",
        metavar="NAME",
        help=f"only these seed genres, e.g. --genres Rock Metal (choices: {choices})",
    )
    c.add_argument("--trigger", choices=["manual", "cron"], default="manual")
    c.add_argument("--dry-run", action="store_true", help="list candidates, ingest nothing")

    commands.add_parser("stats", help="recompute feature_stats (z-score mean/std) from the catalog")
    e = commands.add_parser("evict", help="delete least recently used songs above the catalog cap")
    e.add_argument("--dry-run", action="store_true", help="report what would go, delete nothing")
    r = commands.add_parser(
        "clean", help="list stored songs the originals filter rejects today; --confirm removes them"
    )
    r.add_argument("--confirm", metavar="CODE", help="the code a run without it gave for its list")
    commands.add_parser("map", help="recompute the 2D song map (track_map) from the catalog")
    q = commands.add_parser("evaluate", help="measure match quality on the catalog (reads only)")
    q.add_argument("--out", type=Path, help="also write the numbers to this JSON file")
    q.add_argument("--weights", action="store_true", help="also test weights for the six parts")
    return parser


def run_evaluate(out: Path | None, *, weights: bool = False) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    engine = worker_engine(settings)
    try:
        report = evaluate.run(make_session_factory(engine), out=out, weights=weights)
    finally:
        engine.dispose()
    parts = {"Match quality": to_markdown(report)}
    if weights:
        parts["Weights"] = weights_markdown(report["weights"])
    parts["Rule breakers"] = evaluate.rule_breakers_markdown(report["rule_breakers"])
    tables = "\n".join(parts.values())
    print(tables)
    for title, table in parts.items():
        evaluate.notice(title, table)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(tables)
    return 0


def run_stats() -> int:
    """Recompute the normalisation stats now (a crawl does this after adding songs)."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    engine = worker_engine(settings)
    try:
        tracks = recompute_stats(make_session_factory(engine))
    finally:
        engine.dispose()
    print(json.dumps({"stats_tracks": tracks}))
    return 0


def run_map() -> int:
    """Recompute the song map now (crawls and evictions do this when it is stale)."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    engine = worker_engine(settings)
    try:
        result = map_now(make_session_factory(engine), engine=engine)
    finally:
        engine.dispose()
    print(json.dumps(result))
    return 1 if result.get("locked_out") else 0


def map_now(
    sessions: sessionmaker[Session], *, engine: Engine | None = None
) -> dict[str, int | bool]:
    """Recompute the map. With `engine`, only under the crawl lock: a crawl or eviction
    refreshes the map itself, and two recomputes at once would race (both delete and
    re-insert every row: duplicate keys, or a song deleted between layout and insert)."""
    if engine is None:
        return {"map_tracks": recompute_map(sessions)}
    with advisory_lock(engine) as acquired:
        if not acquired:
            return {"locked_out": True}
        return {"map_tracks": recompute_map(sessions)}


def select_genres(names: list[str] | None) -> dict[int, str]:
    if not names:
        return CHART_GENRES
    wanted = {n.lower() for n in names}
    chosen = {gid: name for gid, name in CHART_GENRES.items() if name.lower() in wanted}
    unknown = wanted - {name.lower() for name in chosen.values()}
    if unknown:
        raise SystemExit(f"unknown genre(s): {', '.join(sorted(unknown))}")
    return chosen


def worker_engine(settings: Settings) -> Engine:
    """The worker's pool, sized by the same settings as the app (both share Supabase's pooler)."""
    return make_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )


def check_schema(settings: Settings) -> SchemaState:
    """The database's schema versus this code's head (a short-lived connection)."""
    engine = make_engine(settings.database_url, pool_size=1, max_overflow=0)
    try:
        with engine.connect() as conn:
            return schema_state(conn)
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    # Only the deploy migrates (Task 11): never touch a schema this code doesn't match.
    state = check_schema(settings)
    if state != "current":
        logger.warning("schema_not_current", extra={"state": state, "command": args.command})
        result = {"skipped": f"schema {state}"}
        print(json.dumps(result))
        write_github_summary(result)
        return 0
    if args.command == "stats":
        return run_stats()
    if args.command == "evict":
        return run_evict(dry_run=args.dry_run)
    if args.command == "clean":
        return run_clean(args.confirm)
    if args.command == "map":
        return run_map()
    if args.command == "evaluate":
        return run_evaluate(args.out, weights=args.weights)
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    genres = select_genres(args.genres)

    engine = worker_engine(settings)
    try:
        with ItunesClient.from_settings(settings) as itunes:
            ingestor = Ingestor(
                make_session_factory(engine),
                itunes,
                make_analyzer(ClapEmbedder.from_settings(settings)),
                failure_backoff=timedelta(days=settings.failure_backoff_days),
                failure_backoff_max=timedelta(days=settings.failure_backoff_max_days),
            )
            report = crawl(
                engine=engine,
                sessions=make_session_factory(engine),
                itunes=itunes,
                ingestor=ingestor,
                limit=args.limit,
                cfg=PlanSettings.from_settings(settings),
                workers=args.workers or settings.worker_concurrency,
                chart_size=args.chart_size or settings.crawl_chart_size,
                genres=genres,
                countries=settings.chart_countries,
                trigger=args.trigger,
                stale_after=timedelta(hours=settings.stale_run_hours),
                dry_run=args.dry_run,
            )
    finally:
        engine.dispose()

    result = summarise(report)
    print(json.dumps(result))
    write_github_summary(result)
    return 0


def run_evict(*, dry_run: bool) -> int:
    """Evict now, under the crawl lock so it never races a crawl's ingest."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    engine = worker_engine(settings)
    try:
        with advisory_lock(engine) as acquired:
            if not acquired:
                print(json.dumps({"locked_out": True}))
                return 1
            result = evict_now(
                make_session_factory(engine),
                now=datetime.now(UTC),
                cfg=EvictSettings.from_settings(settings),
                dry_run=dry_run,
            )
    finally:
        engine.dispose()
    print(json.dumps(result))
    return 0


def evict_now(
    sessions: sessionmaker[Session], *, now: datetime, cfg: EvictSettings, dry_run: bool
) -> dict[str, object]:
    """Evict, then refresh the normalisation stats if they are stale (a real run
    only), so search never ranks with stats from a catalog that no longer exists."""
    report = evict(sessions, now=now, cfg=cfg, dry_run=dry_run)
    stats_tracks = 0 if dry_run else refresh_stats_if_stale(sessions)
    map_tracks = 0 if dry_run else safe_refresh_map(sessions)  # after the stats it uses
    return asdict(report) | {
        "dry_run": dry_run,
        "stats_tracks": stats_tracks,
        "map_tracks": map_tracks,
    }


def run_clean(confirm: str | None) -> int:
    """List the songs the filter rejects today or, given the list's code, remove them (under
    the crawl lock, so no crawl or map recompute runs at the same time)."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    engine = worker_engine(settings)
    sessions = make_session_factory(engine)
    try:
        if confirm is None:
            result = clean_now(sessions, now=datetime.now(UTC), confirm=None)
        else:
            with advisory_lock(engine) as acquired:
                if not acquired:
                    print("A crawl is running. Nothing was deleted; try again when it's done.")
                    return 1
                result = clean_now(sessions, now=datetime.now(UTC), confirm=confirm)
    finally:
        engine.dispose()
    page = clean_markdown(result)
    print(page)
    evaluate.notice("Remove non-originals", page)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(page)
    return 1 if result["refused"] else 0


def clean_now(
    sessions: sessionmaker[Session], *, now: datetime, confirm: str | None
) -> dict[str, object]:
    """Clean, then refresh the stats and the map if songs went (as after an eviction)."""
    report = clean(sessions, now=now, confirm=confirm)
    return {
        "found": [f.label for f in report.found],
        "code": report.code,
        "removed": report.removed,
        "refused": report.refused,
        "stats_tracks": refresh_stats_if_stale(sessions) if report.removed else 0,
        "map_tracks": safe_refresh_map(sessions) if report.removed else 0,
    }


def clean_markdown(result: dict[str, object]) -> str:
    """The run's page: what happened first, then the songs."""
    found: list[str] = result["found"]
    songs = f"{len(found)} song{'' if len(found) == 1 else 's'}"
    if result["removed"]:
        head = (
            f"### Removed {songs} from the catalog\n\n"
            f"Statistics now cover {result['stats_tracks']} songs, the map {result['map_tracks']}."
        )
    elif not found:
        head = "### Nothing to remove\n\nNo stored song breaks the originals rules."
    else:
        why = "The code doesn't match this list. " if result["refused"] else ""
        head = (
            f"### {songs} would be removed\n\n{why}Nothing was deleted. To delete exactly these, "
            f"run it again with this code: `{result['code']}`"
        )
    return "\n".join([head, "", *(f"- {line}" for line in found)]) + "\n"


def summarise(report: CrawlReport) -> dict[str, object]:
    result: dict[str, object] = {
        "locked_out": report.locked_out,
        "stale_runs_closed": report.stale_runs_closed,
        "orphaned_previews_deleted": report.orphaned_previews_deleted,
        "charts_read": report.charts_read,
        "candidates": len(report.candidates),
        "candidates_by_reason": report.candidates_by_reason,
        "rejected": report.rejected,
        "new_artists": report.new_artists,
        "plan_api_calls": report.plan_api_calls,
        "no_preview": report.no_preview,
        "evicted": report.evicted,
        "catalog_tracks": report.catalog_tracks,
        "db_mb": round(report.db_bytes / 1024**2, 1),
        "db_size_warning": report.db_size_warning,
        "stats_tracks": report.stats_tracks,
        "map_tracks": report.map_tracks,
    }
    if report.summary:
        s = report.summary
        seconds = [r.seconds for r in s.results]
        result |= {
            "run_id": s.run_id,
            "added": s.added,
            "skipped": s.skipped,
            "failed": s.failed,
            "errors": dict(Counter(_error_kind(r.error) for r in s.results if r.error)),
            "mean_seconds_per_track": round(sum(seconds) / len(seconds), 2) if seconds else None,
        }
    return result


def _error_kind(error: str) -> str:
    return error.split(":", 1)[0]


def write_github_summary(result: dict[str, object]) -> None:
    """On GitHub Actions, show the result on the run's page (Job summary)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    rows = "\n".join(f"| {k} | {v} |" for k, v in result.items())
    warning = (
        f"\n> **Database size:** {result['db_mb']} MB, over 90% of the budget. "
        "Lower the catalog cap or move to a bigger database.\n"
        if result.get("db_size_warning")
        else ""
    )
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"### Catalog crawl\n| | |\n|---|---|\n{rows}\n{warning}")


if __name__ == "__main__":
    sys.exit(main())
