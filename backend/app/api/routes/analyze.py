"""Analyse a song so it can be the query of a recommendation (Task 9).

`POST /api/analyze/itunes/{itunes_track_id}`:
1. already in the catalog (or another release of a catalog song) -> its `track_id`;
2. a rule-breaking song analysed in the last hour -> its `analysis_id` again;
3. otherwise analyse it (counts toward the visitor's limit and the analysis queue):
   passes the catalog rules -> stored like a crawled song, added to the index now;
   breaks them -> features kept in memory only, `analysis_id`.

Plain `def`s: they run in FastAPI's thread pool; the analysis itself is serialized
(one at a time) inside the analyser.
"""

import logging
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile
from fastapi import Path as PathParam

from app.api.deps import get_services, visitor_ip
from app.api.errors import ApiError, itunes_limited
from app.api.limits import BusyError
from app.api.queries import catalog_by_key, map_points, song_out
from app.api.schemas import AnalyzeOut
from app.api.services import Services
from app.audio.errors import AudioError
from app.db.models import Track
from app.ingest.pipeline import (
    EXPECTED_FAILURES,
    FeatureValidationError,
    Outcome,
    validate_features,
)
from app.ingest.rules import catalog_rejection
from app.itunes.client import PREVIEW_PREFIX, PREVIEW_SUFFIX, ItunesError, ItunesUnavailableError
from app.similarity.catalog import song_key

logger = logging.getLogger(__name__)
router = APIRouter(tags=["songs"])

ITUNES_DOWN = ApiError(
    503, "itunes_unavailable", "We couldn't reach iTunes. Try again in a minute."
)
BAD_AUDIO = ApiError(422, "bad_audio", "We couldn't analyse this song's audio.")


@contextmanager
def analysis_slot(services: Services, visitor: str) -> Iterator[None]:
    """Admission for one analysis: the queue first (never blocks), then the visitor's
    allowance, so a "busy" answer doesn't use up the visitor's 5 a minute."""
    try:
        with services.gate.slot():
            if not services.limiter.allow(visitor):
                raise ApiError(
                    429, "rate_limited", "That's a lot of songs at once. Wait a minute and retry."
                )
            yield
    except BusyError:
        raise ApiError(
            503, "busy", "The server is analysing other songs. Try again in a moment."
        ) from None


def _stored(services: Services, track_id: int) -> AnalyzeOut:
    with services.sessions() as session:
        track = session.get(Track, track_id)
        if track is None:  # evicted since its id was found
            raise ApiError(404, "not_found", "We couldn't find that song.")
        point = map_points(session, [track_id]).get(track_id)
        return AnalyzeOut(
            track_id=track_id, analysis_id=None, song=song_out(track, point), stored=True
        )


@router.post("/analyze/itunes/{itunes_track_id}", response_model=AnalyzeOut)
def analyze_itunes(
    itunes_track_id: Annotated[int, PathParam(gt=0)],
    services: Annotated[Services, Depends(get_services)],
    visitor: Annotated[str, Depends(visitor_ip)],
) -> AnalyzeOut:
    ingestor = services.ingestor
    existing = ingestor.track_id_with_current_features(itunes_track_id)
    if existing is not None:
        return _stored(services, existing)

    cached = services.cache.find_itunes(itunes_track_id)
    if cached is not None:
        song = services.cache.song(cached)
        return AnalyzeOut(track_id=None, analysis_id=cached, song=song, stored=False)

    if not services.itunes_limiter.allow(visitor):  # each lookup spends the shared budget
        raise itunes_limited()
    try:
        song = services.itunes.lookup_one(itunes_track_id)
    except ItunesError as exc:
        logger.warning("analyze_lookup_failed", extra={"error": type(exc).__name__})
        raise ITUNES_DOWN from None
    if song is None:
        raise ApiError(404, "not_found", "We couldn't find that song on iTunes.")

    with services.sessions() as session:
        release = catalog_by_key(session, [song]).get(song_key(song.artist, song.title))
    if release is not None:  # another release of a catalog song: no need to analyse
        return _stored(services, release.id)

    with analysis_slot(services, visitor):
        rejection = catalog_rejection(song, services.settings.min_track_seconds)
        if rejection is None:
            result = ingestor.ingest_track(song, source="on_demand")
            if result.track_id is None:
                if result.unavailable:
                    raise ITUNES_DOWN
                logger.info("analyze_failed", extra={"itunes_track_id": itunes_track_id})
                raise BAD_AUDIO
            if result.outcome in (Outcome.ADDED, Outcome.REEXTRACTED):
                services.index.add_tracks([result.track_id])
            return _stored(services, result.track_id)

        try:
            features = ingestor.analyze_track(song)
        except ItunesUnavailableError:
            raise ITUNES_DOWN from None
        except EXPECTED_FAILURES:
            logger.info("analyze_failed", extra={"itunes_track_id": itunes_track_id}, exc_info=True)
            raise BAD_AUDIO from None
        out = song_out(song)
        key = services.cache.put(
            features.groups, raw=features.raw, itunes_track_id=itunes_track_id, song=out
        )
        logger.info(
            "analyzed_not_stored", extra={"itunes_track_id": itunes_track_id, "rule": rejection}
        )
        return AnalyzeOut(track_id=None, analysis_id=key, song=out, stored=False)


@router.post("/analyze/upload", response_model=AnalyzeOut)
def analyze_upload(
    file: UploadFile,
    services: Annotated[Services, Depends(get_services)],
    visitor: Annotated[str, Depends(visitor_ip)],
) -> AnalyzeOut:
    """Analyse an uploaded song for this visitor only: never stored, deleted afterwards.

    The size cap is enforced before this runs (`BodyLimitMiddleware` in `create_app`). The
    copy uses our preview naming (`musicrec-*.m4a`), so a hard-killed process's leftover
    is removed by the crawl's `sweep_orphaned_previews`; ffmpeg reads the real format
    from the content, not the name.
    """
    path: Path | None = None
    try:
        fd, name = tempfile.mkstemp(prefix=PREVIEW_PREFIX, suffix=PREVIEW_SUFFIX)
        path = Path(name)
        with os.fdopen(fd, "wb") as out:
            shutil.copyfileobj(file.file, out, length=1024 * 1024)
        if path.stat().st_size == 0:
            raise ApiError(422, "bad_audio", "That file is empty.")
        with analysis_slot(services, visitor):
            try:
                features = services.analyze(path)
                validate_features(features, services.ingestor.feature_version)
            except (AudioError, FeatureValidationError):
                logger.info("upload_analysis_failed", exc_info=True)
                raise ApiError(
                    422, "bad_audio", "We couldn't read that file as audio. Try an MP3 or M4A."
                ) from None
        key = services.cache.put(features.groups, raw=features.raw)
        logger.info("upload_analyzed", extra={"bytes": path.stat().st_size})
        return AnalyzeOut(track_id=None, analysis_id=key, song=None, stored=False)
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
