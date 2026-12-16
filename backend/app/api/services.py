"""Everything the song endpoints need, built once at startup (Task 9).

Building takes a while (the CLAP model, the whole catalog index), so `create_app` runs
it in a background thread: the server answers /api/health at once and /api/ready says
"loading" until this returns. Tests pass their own factory with fakes.
"""

import logging
import math
import os
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.analysis_cache import AnalysisCache
from app.api.limits import AnalysisGate, VisitorLimiter
from app.audio.clap import ClapEmbedder
from app.core.config import Settings
from app.db.session import make_session_factory
from app.ingest.pipeline import Analyzer, Ingestor, make_analyzer
from app.itunes.client import ItunesClient
from app.similarity.live import LiveIndex

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Services:
    sessions: sessionmaker[Session]
    itunes: ItunesClient
    ingestor: Ingestor
    analyze: Analyzer  # the same serialized analyser the Ingestor uses: one analysis at a time
    index: LiveIndex
    cache: AnalysisCache
    gate: AnalysisGate
    limiter: VisitorLimiter  # analyses per visitor
    itunes_limiter: VisitorLimiter  # iTunes searches/lookups per visitor (shared 20/min)
    settings: Settings
    clock: Callable[[], datetime] = utc_now

    def close(self) -> None:
        close = getattr(self.itunes, "close", None)
        if close is not None:
            close()


WARM_UP_SECONDS = 5  # above librosa's 3 s minimum per window, so CLAP is reached too


def _warm_up(analyze: Analyzer) -> bool:
    """Analyse a short 440 Hz tone, so the first visitor doesn't wait for lazy loading
    (the CLAP model loads on its first use). True if the whole analysis ran."""
    fd, name = tempfile.mkstemp(prefix="musicrec-warmup-", suffix=".wav")
    os.close(fd)
    path = Path(name)
    try:
        rate = 22_050
        t = np.arange(WARM_UP_SECONDS * rate) / rate
        samples = (0.3 * np.sin(2 * math.pi * 440 * t) * 32767).astype("<i2")
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(samples.tobytes())
        try:
            analyze(path)
        except Exception:  # startup goes on; the first visitor just waits longer
            logger.warning("warm_up_analysis_failed", exc_info=True)
            return False
        return True
    finally:
        path.unlink(missing_ok=True)


def build_services(settings: Settings, engine: Engine) -> Services:
    """Production services: real iTunes client, CLAP, the catalog index."""
    sessions = make_session_factory(engine)
    index = LiveIndex(sessions)
    index.load()  # first: a database problem fails fast, before the slow model load
    itunes = ItunesClient.from_settings(settings, request_path=True)
    analyze = make_analyzer(ClapEmbedder.from_settings(settings))
    _warm_up(analyze)
    return Services(
        sessions=sessions,
        itunes=itunes,
        ingestor=Ingestor(
            sessions,
            itunes,
            analyze,
            failure_backoff=timedelta(days=settings.failure_backoff_days),
            failure_backoff_max=timedelta(days=settings.failure_backoff_max_days),
        ),
        analyze=analyze,
        index=index,
        cache=AnalysisCache(settings.analysis_cache_ttl_minutes * 60, settings.analysis_cache_max),
        gate=AnalysisGate(settings.analysis_max_waiting),
        limiter=VisitorLimiter(settings.visitor_analyses_per_minute),
        itunes_limiter=VisitorLimiter(settings.visitor_itunes_per_minute),
        settings=settings,
    )
