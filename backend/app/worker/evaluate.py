"""`python -m app.worker evaluate`: measure match quality on the stored catalog (Task 12).

Reads only: the transaction is READ ONLY, so even a bug can't change production data.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.audio.features import FEATURE_VERSION
from app.db.models import Track
from app.similarity.catalog import load_catalog
from app.similarity.evaluate import EvalSongs, evaluate
from app.similarity.index import SimilarityIndex
from app.similarity.stats import compute_stats, load_stats


@contextmanager
def read_only(sessions: sessionmaker[Session]) -> Iterator[Session]:
    """One consistent, read-only view: a crawl adding songs meanwhile can't mix in."""
    with sessions() as session:
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        yield session


def load_songs(sessions: sessionmaker[Session]) -> tuple[SimilarityIndex, EvalSongs, np.ndarray]:
    """The live index, what's known about each row, and the model's raw genre scores."""
    with read_only(sessions) as session:
        catalog = load_catalog(session, FEATURE_VERSION)
        stats = load_stats(session, FEATURE_VERSION)
        about = {
            row.id: row
            for row in session.execute(
                select(Track.id, Track.artist, Track.itunes_artist_id, Track.itunes_genre)
            )
        }
    index = SimilarityIndex(catalog, stats or compute_stats(catalog.groups))
    rows = [about[int(t)] for t in catalog.track_ids]
    songs = EvalSongs(
        keys=catalog.song_keys,
        genres=[r.itunes_genre for r in rows],
        artists=[
            f"id:{r.itunes_artist_id}" if r.itunes_artist_id else f"name:{r.artist.casefold()}"
            for r in rows
        ],
    )
    return index, songs, catalog.groups["genre"]


def run(sessions: sessionmaker[Session], *, out: Path | None = None) -> dict[str, object]:
    index, songs, genre_scores = load_songs(sessions)
    report = evaluate(index, songs, genre_scores)
    if out:
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report
