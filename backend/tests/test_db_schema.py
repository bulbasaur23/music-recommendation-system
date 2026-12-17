"""Integration tests against a real Postgres + pgvector (the migrated test DB)."""

from datetime import UTC, datetime

import numpy as np
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.db.base import Base, include_object
from app.db.models import (
    FEATURE_GROUPS,
    Artist,
    EvictedTrack,
    FeatureStats,
    Track,
    TrackFeatures,
    TrackMap,
)


def make_track(**overrides) -> Track:
    fields = {
        "itunes_track_id": 1440818839,
        "title": "Blinding Lights",
        "artist": "The Weeknd",
        "preview_url": "https://audio-ssl.itunes.apple.com/preview.m4a",
        "source": "worker",
    }
    return Track(**(fields | overrides))


def make_features(track: Track, version: int = 1) -> TrackFeatures:
    vectors = {group: [0.123456789012, 0.2, 0.3] for group in FEATURE_GROUPS}
    return TrackFeatures(track=track, feature_version=version, raw={"tempo": 171.0}, **vectors)


# ------------------------------------------------------------------ schema


def test_migrations_match_orm_models(db_engine):
    """Alembic's diff between the migrated DB and the models must be empty."""
    with db_engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"include_object": include_object})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_trigram_index_exists_with_gin_trgm_ops(db):
    """Hand-managed index (excluded from the diff above), so check it explicitly."""
    definition = db.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_tracks_search_trgm'")
    )
    assert definition is not None
    assert "USING gin" in definition
    assert "gin_trgm_ops" in definition


def test_clap_is_half_precision_and_the_other_groups_are_not(db):
    """Task 8c: CLAP is 2,048 of a song's 2,643 vector bytes; float16 halves it. The
    small groups keep float32 (their values fall outside float16's comfortable range)."""
    types = dict(
        db.execute(
            text(
                "SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
                "WHERE a.attrelid = 'track_features'::regclass AND a.attnum > 0"
            )
        ).all()
    )
    assert types["clap"] == "halfvec"
    assert {types[g] for g in FEATURE_GROUPS if g != "clap"} == {"vector"}


def test_extensions_installed(db):
    names = set(db.scalars(text("SELECT extname FROM pg_extension")))
    assert {"vector", "pg_trgm"} <= names


# ------------------------------------------------------------- constraints


def test_track_and_features_round_trip(db):
    track = make_track()
    db.add_all([track, make_features(track)])
    db.commit()
    # Without this, the session's identity map hands back the SAME Python objects we
    # added (still holding plain lists) and we'd never test what Postgres returns.
    db.expire_all()

    loaded = db.scalars(select(TrackFeatures)).one()
    assert loaded.track.title == "Blinding Lights"
    assert isinstance(loaded.timbre, list)  # pgvector-python returns list[float]
    # pgvector stores float32 (~7 significant digits). Getting the ROUNDED value
    # back proves this really came from Postgres, not from Python's memory.
    assert loaded.timbre[0] != 0.123456789012
    assert loaded.timbre[0] == pytest.approx(float(np.float32(0.123456789012)))
    assert loaded.raw == {"tempo": 171.0}
    assert loaded.created_at.tzinfo is not None  # timezone-aware


def test_duplicate_itunes_track_id_is_rejected(db):
    db.add(make_track())
    db.commit()
    db.add(make_track(title="Some other title"))
    with pytest.raises(IntegrityError, match="uq_tracks_itunes_track_id"):
        db.commit()
    db.rollback()


def test_upsert_on_conflict_do_nothing_is_idempotent(db):
    """The pattern ingestion will use: inserting the same track twice is a no-op."""
    row = {
        "itunes_track_id": 42,
        "title": "Song",
        "artist": "Artist",
        "preview_url": "https://example.com/p.m4a",
        "source": "worker",
    }
    stmt = insert(Track).values(**row).on_conflict_do_nothing(index_elements=["itunes_track_id"])
    first = db.execute(stmt.returning(Track.id)).scalar()
    second = db.execute(stmt.returning(Track.id)).scalar()

    assert first is not None
    assert second is None  # conflict -> nothing inserted
    assert db.scalar(select(func.count()).select_from(Track)) == 1


@pytest.mark.parametrize(
    "bad",
    [
        make_track(source="spotify"),  # CHECK source IN (...)
        make_track(title=None),  # NOT NULL
    ],
    ids=["invalid_source", "null_title"],
)
def test_invalid_track_rows_are_rejected(db, bad):
    db.add(bad)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_deleting_track_cascades_to_features(db):
    track = make_track()
    db.add_all([track, make_features(track, 1), make_features(track, 2)])
    db.commit()
    assert db.scalar(select(func.count()).select_from(TrackFeatures)) == 2

    # Delete via SQL so the DATABASE's ON DELETE CASCADE does the work (not the ORM)
    db.execute(text("DELETE FROM tracks WHERE id = :id"), {"id": track.id})
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(TrackFeatures)) == 0


def test_feature_stats_mean_and_std_must_have_same_length(db):
    db.add(
        FeatureStats(
            feature_version=1, group_name="timbre", mean=[0.0, 1.0], std=[1.0], n_tracks=10
        )
    )
    with pytest.raises(IntegrityError, match="mean_std_same_len"):
        db.commit()
    db.rollback()


# ------------------------------------------------------------ vector maths


def test_pgvector_cosine_distance_matches_numpy(db):
    a, b = np.array([1.0, 2.0, 3.0]), np.array([1.0, 2.0, 4.0])
    expected = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b))

    got = db.scalar(
        text("SELECT CAST(:a AS vector) <=> CAST(:b AS vector)"),
        {"a": str(a.tolist()), "b": str(b.tolist())},
    )
    assert got == pytest.approx(expected, rel=1e-6)


# ------------------------------------------------------------- fuzzy search


def test_trigram_search_finds_misspelled_query(db):
    db.add_all(
        [
            make_track(itunes_track_id=1, title="Blinding Lights", artist="The Weeknd"),
            make_track(itunes_track_id=2, title="Bohemian Rhapsody", artist="Queen"),
            make_track(itunes_track_id=3, title="Shape of You", artist="Ed Sheeran"),
        ]
    )
    db.commit()

    query = "blinding lihgts weekend"  # typos on purpose
    haystack = func.lower(Track.title + " " + Track.artist)
    best = db.scalars(
        select(Track).order_by(func.similarity(haystack, query).desc()).limit(1)
    ).one()

    assert best.title == "Blinding Lights"


# ------------------------------------------------- Task 8b: artists, retention


def test_artist_defaults(db):
    artist = Artist(itunes_artist_id=1, name="A")
    db.add(artist)
    db.flush()
    db.refresh(artist)
    assert artist.famous is False
    assert artist.next_check_at is not None  # new artists are due at once
    assert artist.newest_release_date is None
    assert artist.backfill_checked_at is None


def test_artist_rank_must_be_positive(db):
    db.add(make_track(artist_rank=0))
    with pytest.raises(IntegrityError):
        db.flush()


def test_evicted_track_round_trip(db):
    db.add(EvictedTrack(itunes_track_id=42))
    db.flush()
    row = db.get(EvictedTrack, 42)
    db.refresh(row)
    assert row.evicted_at is not None


def test_track_remembers_whose_top_list_ranked_it(db):
    """A joint song is filed under the first-credited artist; the rank belongs to
    the artist whose top list it is in."""
    track = make_track(itunes_artist_id=1482429034, artist_rank=1, ranked_for_artist_id=1500139475)
    db.add(track)
    db.flush()
    db.refresh(track)
    assert (track.itunes_artist_id, track.ranked_for_artist_id) == (1482429034, 1500139475)


def test_tracks_have_preview_missing_at(db):
    """Task 9: when iTunes no longer has a song's preview, the song is marked, not deleted."""
    row = db.execute(
        text(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'tracks' AND column_name = 'preview_missing_at'"
        )
    ).one_or_none()
    assert row == ("timestamp with time zone", "YES")


def test_track_map_follows_track_deletes(db):
    """Task 10: a deleted song takes its map row with it (cascade), and songs whose
    closest match it was point at nothing (SET NULL), never at a missing id."""
    now = datetime(2026, 12, 17, tzinfo=UTC)
    a, b = make_track(itunes_track_id=1), make_track(itunes_track_id=2)
    db.add_all([a, b])
    db.flush()
    db.add_all(
        [
            TrackMap(
                track_id=a.id,
                feature_version=1,
                x=0.1,
                y=0.2,
                nearest_track_id=b.id,
                computed_at=now,
            ),
            TrackMap(
                track_id=b.id,
                feature_version=1,
                x=0.3,
                y=0.4,
                nearest_track_id=a.id,
                computed_at=now,
            ),
        ]
    )
    db.flush()
    a_id, b_id = a.id, b.id
    db.execute(text("DELETE FROM tracks WHERE id = :id"), {"id": b_id})
    db.expire_all()
    assert db.get(TrackMap, b_id) is None
    assert db.get(TrackMap, a_id).nearest_track_id is None
