"""The whole real chain: iTunes API + CDN, ffmpeg, librosa, the CLAP model, Postgres.

Deselected by default; run with ``uv run pytest -m slow`` (needs network, the
CLAP model and the test database). Writes are rolled back after the test.
"""

import tempfile
from pathlib import Path

import pytest

from app.audio.clap import ClapEmbedder
from app.core.config import Settings
from app.db.models import TrackFeatures
from app.ingest.pipeline import Ingestor, Outcome, make_analyzer
from app.itunes.client import ItunesClient

pytestmark = pytest.mark.slow


def leftover_previews() -> set[Path]:
    return set(Path(tempfile.gettempdir()).glob("musicrec-*"))


def test_real_preview_is_ingested_once_and_leaves_no_audio(db_session_factory):
    settings = Settings(_env_file=None)
    embedder = ClapEmbedder.from_settings(settings)
    before = leftover_previews()

    with ItunesClient.from_settings(settings) as itunes:
        [song] = itunes.search("Metallica Master of Puppets", limit=1)
        ingestor = Ingestor(db_session_factory, itunes, make_analyzer(embedder))

        first = ingestor.ingest_track(song)
        second = ingestor.ingest_by_id(song.itunes_track_id)  # no lookup, no download

    assert first.outcome is Outcome.ADDED, first.error
    assert second.outcome is Outcome.SKIPPED
    assert second.track_id == first.track_id
    assert leftover_previews() == before  # the temp preview was deleted

    with db_session_factory() as s:
        features = s.get(TrackFeatures, (first.track_id, ingestor.feature_version))
        top_genre = features.raw["genre_top3"][0][0]
        assert top_genre in {"Metal", "Rock"}
        print(
            f"\n{song.artist} - {song.title}: {first.seconds:.1f} s, top3 = "
            f"{features.raw['genre_top3']}, tempo {features.raw['tempo_bpm']}, "
            f"key {features.raw['key']}"
        )
