"""The ingestion pipeline: one iTunes track in, one stored feature row out.

    check DB ──(has features at FEATURE_VERSION?)── yes ──> SKIPPED (no download)
        │ no
    download preview to a temp file ─> analyze_file ─> temp file deleted (always)
        │
    validate (6 groups, exact sizes, finite)
        │
    ONE transaction: upsert track  +  upsert features  ──> ADDED / REEXTRACTED

Design rules:
- **Idempotent.** Re-running an ingest changes nothing: the version check skips
  finished work, and both writes are upserts (``INSERT ... ON CONFLICT``), so even
  two workers racing on the same song can't create duplicates or crash.
- **Atomic.** Track and features commit together or not at all: the catalog never
  holds a track without features (an invisible hole in kNN).
- **Short transactions.** No connection or transaction is held during the slow part
  (download + analysis, 1-10 s): read briefly, compute outside, write briefly.
- **Expected failures stay local.** A bad preview, an iTunes error or unusable
  features fail that ONE track (logged, counted); the batch goes on. Anything else
  (database down, a bug) aborts the run, which is marked ``failed`` and re-raised.
"""

import logging
import time
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.audio.analyze import GROUP_DIMS, analyze_file
from app.audio.clap import ClapEmbedder
from app.audio.errors import AudioError
from app.audio.features import FEATURE_VERSION, AudioFeatures
from app.db.models import FEATURE_GROUPS, IngestRun, Track, TrackFeatures
from app.itunes.client import ItunesError
from app.itunes.models import ItunesTrack

logger = logging.getLogger(__name__)

Analyzer = Callable[[Path], AudioFeatures]

# Track columns refreshed when a known track is written again. Apple changes
# preview/artwork URLs over time; `source` and `created_at` keep their first value.
METADATA_COLUMNS = (
    "title",
    "artist",
    "album",
    "itunes_genre",
    "duration_ms",
    "preview_url",
    "artwork_url",
    "track_view_url",
)


class FeatureValidationError(Exception):
    """The analyser returned something we must not store (wrong size, NaN, ...)."""


# Failures that belong to ONE track. Everything else is a bug or an outage.
EXPECTED_FAILURES: tuple[type[Exception], ...] = (ItunesError, AudioError, FeatureValidationError)


class PreviewSource(Protocol):
    """What the pipeline needs from iTunes (``ItunesClient`` fits; tests use fakes)."""

    def lookup_one(self, track_id: int) -> ItunesTrack | None: ...

    def download_preview(self, url: str) -> AbstractContextManager[Path]: ...


class Outcome(StrEnum):
    ADDED = "added"  # new track + its features
    REEXTRACTED = "reextracted"  # known track, features for this version were missing
    SKIPPED = "skipped"  # already has features at this version: no work done
    FAILED = "failed"  # expected per-track failure (see EXPECTED_FAILURES)
    NOT_FOUND = "not_found"  # iTunes has no playable song with this id


@dataclass(frozen=True)
class IngestResult:
    itunes_track_id: int
    outcome: Outcome
    track_id: int | None = None  # our database id (None if nothing is stored)
    error: str | None = None
    seconds: float = 0.0


@dataclass
class RunSummary:
    run_id: int
    added: int = 0  # ADDED + REEXTRACTED: feature rows written
    skipped: int = 0
    failed: int = 0
    results: list[IngestResult] = field(default_factory=list)

    def record(self, result: IngestResult) -> None:
        self.results.append(result)
        if result.outcome in (Outcome.ADDED, Outcome.REEXTRACTED):
            self.added += 1
        elif result.outcome is Outcome.SKIPPED:
            self.skipped += 1
        else:
            self.failed += 1


def make_analyzer(embedder: ClapEmbedder, max_windows: int = 4) -> Analyzer:
    """The production analyser: librosa groups + CLAP groups."""

    def analyze(path: Path) -> AudioFeatures:
        return analyze_file(path, max_windows=max_windows, embedder=embedder)

    return analyze


def validate_features(features: AudioFeatures, expected_version: int) -> None:
    """Refuse anything the kNN index can't use. The `vector` columns have no fixed
    size (Task 2 decision), so the sizes are enforced here, before writing."""
    if features.version != expected_version:
        raise FeatureValidationError(
            f"features are version {features.version}, expected {expected_version}"
        )
    missing = set(GROUP_DIMS) - set(features.groups)
    extra = set(features.groups) - set(GROUP_DIMS)
    if missing or extra:
        raise FeatureValidationError(f"groups missing={sorted(missing)} extra={sorted(extra)}")
    for group, dim in GROUP_DIMS.items():
        vector = np.asarray(features.groups[group])
        if vector.shape != (dim,):
            raise FeatureValidationError(f"{group}: shape {vector.shape}, expected ({dim},)")
        if not np.isfinite(vector).all():
            raise FeatureValidationError(f"{group}: contains NaN or inf")


class Ingestor:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        itunes: PreviewSource,
        analyze: Analyzer,
        *,
        feature_version: int = FEATURE_VERSION,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._sessions = session_factory
        self._itunes = itunes
        self._analyze = analyze
        self.feature_version = feature_version
        self._clock = clock

    # ------------------------------------------------------------ one track

    def ingest_track(self, track: ItunesTrack, *, source: str = "worker") -> IngestResult:
        """Ingest a track we already have metadata for (worker path)."""
        start = self._clock()
        existing = self.track_id_with_current_features(track.itunes_track_id)
        if existing is not None:
            return self._done(track.itunes_track_id, Outcome.SKIPPED, start, track_id=existing)
        return self._fetch_analyze_store(track, source, start)

    def ingest_by_id(self, itunes_track_id: int, *, source: str = "on_demand") -> IngestResult:
        """Ingest by iTunes id (on-demand path). Checks the DB before spending an API call."""
        start = self._clock()
        existing = self.track_id_with_current_features(itunes_track_id)
        if existing is not None:
            return self._done(itunes_track_id, Outcome.SKIPPED, start, track_id=existing)
        try:
            track = self._itunes.lookup_one(itunes_track_id)
        except ItunesError as exc:
            return self._done(itunes_track_id, Outcome.FAILED, start, error=_describe(exc))
        if track is None:
            return self._done(itunes_track_id, Outcome.NOT_FOUND, start)
        return self._fetch_analyze_store(track, source, start)

    def track_id_with_current_features(self, itunes_track_id: int) -> int | None:
        """Our track id if it already has features at this version, else None."""
        with self._sessions() as session:  # short read; closed before any slow work
            return session.scalar(
                select(Track.id)
                .join(TrackFeatures)
                .where(
                    Track.itunes_track_id == itunes_track_id,
                    TrackFeatures.feature_version == self.feature_version,
                )
            )

    def _fetch_analyze_store(self, track: ItunesTrack, source: str, start: float) -> IngestResult:
        try:
            # The temp file exists only inside this block; it is deleted on exit,
            # whether analysis succeeds or raises (download_preview's `finally`).
            with self._itunes.download_preview(str(track.preview_url)) as path:
                features = self._analyze(path)
            validate_features(features, self.feature_version)
        except EXPECTED_FAILURES as exc:
            return self._done(track.itunes_track_id, Outcome.FAILED, start, error=_describe(exc))

        track_id, inserted = self._store(track, source, features)
        outcome = Outcome.ADDED if inserted else Outcome.REEXTRACTED
        return self._done(track.itunes_track_id, outcome, start, track_id=track_id)

    def _store(self, track: ItunesTrack, source: str, features: AudioFeatures) -> tuple[int, bool]:
        """Upsert track + features in ONE transaction. Returns (track id, newly inserted?)."""
        track_stmt = insert(Track).values(**_track_row(track, source))
        track_stmt = track_stmt.on_conflict_do_update(
            index_elements=[Track.itunes_track_id],
            set_={col: track_stmt.excluded[col] for col in METADATA_COLUMNS},
        ).returning(
            Track.id,
            # Postgres trick: a freshly INSERTed row has xmax = 0; a row the
            # ON CONFLICT branch UPDATEd carries our transaction id instead.
            text("(xmax = 0) AS inserted"),
        )

        vectors = {
            group: np.asarray(features.groups[group], dtype=np.float32) for group in FEATURE_GROUPS
        }
        # `begin()`: commit on success, roll back on ANY exception, always close
        with self._sessions.begin() as session:
            track_id, inserted = session.execute(track_stmt).one()
            features_stmt = insert(TrackFeatures).values(
                track_id=track_id,
                feature_version=features.version,
                raw=features.raw,
                **vectors,
            )
            features_stmt = features_stmt.on_conflict_do_update(
                index_elements=[TrackFeatures.track_id, TrackFeatures.feature_version],
                set_={col: features_stmt.excluded[col] for col in (*FEATURE_GROUPS, "raw")}
                | {"created_at": func.now()},
            )
            session.execute(features_stmt)
        return track_id, bool(inserted)

    def _done(
        self,
        itunes_track_id: int,
        outcome: Outcome,
        start: float,
        *,
        track_id: int | None = None,
        error: str | None = None,
    ) -> IngestResult:
        result = IngestResult(
            itunes_track_id=itunes_track_id,
            outcome=outcome,
            track_id=track_id,
            error=error,
            seconds=round(self._clock() - start, 3),
        )
        log = logger.warning if outcome is Outcome.FAILED else logger.info
        log(
            "ingest_track",
            extra={
                "itunes_track_id": itunes_track_id,
                "outcome": outcome.value,
                "track_id": track_id,
                "seconds": result.seconds,
                **({"error": error} if error else {}),
            },
        )
        return result

    # ------------------------------------------------------------ a batch

    def ingest_many(
        self,
        tracks: Iterable[ItunesTrack],
        *,
        source: str = "worker",
        trigger: str = "manual",
    ) -> RunSummary:
        """Ingest a batch, logged as one `ingest_runs` row.

        Per-track failures are counted and the batch continues; an unexpected error
        (or Ctrl-C) marks the run `failed` with the error text and re-raises.
        """
        summary = RunSummary(run_id=self._start_run(trigger))
        try:
            for track in tracks:
                summary.record(self.ingest_track(track, source=source))
        except BaseException as exc:
            self._finish_run(summary, "failed", _describe(exc))
            raise
        self._finish_run(summary, "succeeded")
        logger.info(
            "ingest_run_finished",
            extra={
                "run_id": summary.run_id,
                "added": summary.added,
                "skipped": summary.skipped,
                "failed": summary.failed,
            },
        )
        return summary

    def _start_run(self, trigger: str) -> int:
        # Committed straight away, so a run in progress is visible to anyone looking
        with self._sessions.begin() as session:
            run = IngestRun(trigger=trigger)
            session.add(run)
            session.flush()  # sends the INSERT, which fills run.id from the database
            return run.id

    def _finish_run(self, summary: RunSummary, status: str, error: str | None = None) -> None:
        stmt = (
            update(IngestRun)
            .where(IngestRun.id == summary.run_id)
            .values(
                status=status,
                finished_at=datetime.now(UTC),
                tracks_added=summary.added,
                tracks_skipped=summary.skipped,
                tracks_failed=summary.failed,
                error=error,
            )
        )
        try:
            with self._sessions.begin() as session:
                session.execute(stmt)
        except Exception:
            if status == "succeeded":
                raise
            # Already failing (maybe the DB itself is down): don't hide the original
            # error behind this one. The run row stays "running" (stale), which is visible.
            logger.exception("ingest_run_finish_failed", extra={"run_id": summary.run_id})


def _track_row(track: ItunesTrack, source: str) -> dict[str, Any]:
    def url(value: object) -> str | None:
        return str(value) if value is not None else None

    return {
        "itunes_track_id": track.itunes_track_id,
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "itunes_genre": track.itunes_genre,
        "duration_ms": track.duration_ms,
        "preview_url": str(track.preview_url),
        "artwork_url": url(track.artwork_url),
        "track_view_url": url(track.track_view_url),
        "source": source,
    }


def _describe(exc: BaseException) -> str:
    message = str(exc)
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
