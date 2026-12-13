"""End to end: real ItunesClient download (HTTP mocked by respx) -> real ffmpeg +
librosa analysis -> real Postgres. Only CLAP is faked (a 0.6 GB model has no
place in a unit test run). Proves the project's core rule: the audio file is
gone afterwards, whether the ingest succeeds or fails.
"""

import io
import os
import shutil
from pathlib import Path

import httpx
import numpy as np
import pytest
import respx
import soundfile as sf

from app.audio.analyze import analyze_file
from app.audio.clap import CLAP_DIM, GENRE_DIM, ClapResult
from app.audio.genre_prompts import GENRE_LABELS
from app.db.models import Track, TrackFeatures
from app.ingest.pipeline import Ingestor, Outcome
from app.itunes.client import ItunesClient
from app.itunes.models import ItunesTrack
from tests.audio_signals import C_MAJOR_PROGRESSION, SR, progression

if shutil.which("ffmpeg") is None:  # skip locally, fail in CI
    if os.environ.get("CI"):
        raise RuntimeError("ffmpeg is required in CI")
    pytest.skip("ffmpeg not installed", allow_module_level=True)

PREVIEW_URL = "https://audio-ssl.itunes.apple.com/itunes-assets/e2e/preview.m4a"


class FakeEmbedder:
    """Stands in for ClapEmbedder.analyze with correctly shaped output."""

    def analyze(self, windows):
        embedding = np.ones(CLAP_DIM, dtype=np.float32) / np.sqrt(CLAP_DIM)
        probs = np.full(GENRE_DIM, 1 / GENRE_DIM, dtype=np.float32)
        return ClapResult(embedding, probs, GENRE_LABELS, n_chunks=len(windows))


class NoLimit:
    def acquire(self) -> float:
        return 0.0


class RecordingAnalyzer:
    """The real analyser, plus a record of the temp file it was given."""

    def __init__(self) -> None:
        self.paths: list[Path] = []
        self.existed_during_analysis: list[bool] = []

    def __call__(self, path: Path):
        self.paths.append(path)
        self.existed_during_analysis.append(path.exists())
        return analyze_file(path, embedder=FakeEmbedder())


def wav_bytes() -> bytes:
    """12 s of a C-major chord progression, as WAV bytes (served as the "preview")."""
    audio = progression(C_MAJOR_PROGRESSION, seconds_each=1.5, repeats=2)
    buffer = io.BytesIO()
    sf.write(buffer, audio, SR, format="WAV")
    return buffer.getvalue()


def track() -> ItunesTrack:
    return ItunesTrack(
        itunes_track_id=777_000_001,
        title="Test Progression",
        artist="Synthetic",
        preview_url=PREVIEW_URL,
    )


@pytest.fixture
def setup(db_session_factory):
    itunes = ItunesClient(limiter=NoLimit(), sleep=lambda s: None)
    analyzer = RecordingAnalyzer()
    yield Ingestor(db_session_factory, itunes, analyzer), analyzer
    itunes.close()


@respx.mock
def test_ingest_downloads_analyses_stores_and_deletes_the_audio(setup, db_session_factory):
    ingestor, analyzer = setup
    respx.get(PREVIEW_URL).mock(return_value=httpx.Response(200, content=wav_bytes()))

    result = ingestor.ingest_track(track())

    assert result.outcome is Outcome.ADDED
    [path] = analyzer.paths
    assert analyzer.existed_during_analysis == [True]
    assert not path.exists()  # the core rule: no audio left behind

    with db_session_factory() as s:
        stored = s.get(Track, result.track_id)
        assert stored.title == "Test Progression"
        features = s.get(TrackFeatures, (result.track_id, 1))
        assert len(features.clap) == CLAP_DIM
        assert len(features.genre) == GENRE_DIM
        assert features.raw["track_seconds"] == pytest.approx(12.0, abs=0.2)
        assert features.raw["key"] == "C major"


@respx.mock
def test_audio_is_deleted_even_when_analysis_fails(setup, db_session_factory):
    ingestor, analyzer = setup
    respx.get(PREVIEW_URL).mock(return_value=httpx.Response(200, content=b"not audio" * 100))

    result = ingestor.ingest_track(track())

    assert result.outcome is Outcome.FAILED
    assert "AudioDecodeError" in result.error
    [path] = analyzer.paths
    assert analyzer.existed_during_analysis == [True]
    assert not path.exists()
    with db_session_factory() as s:
        assert s.query(Track).count() == 0
