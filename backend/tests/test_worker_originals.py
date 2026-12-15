"""Originals-only filter (Task 8b): real titles from the iTunes recon, no DB or network."""

from collections import Counter
from datetime import date

import pytest

from app.similarity.catalog import song_key
from app.worker.originals import album_is_original, pick_originals, track_rejection
from tests.ingest_fakes import itrack

OZZY = 886834


@pytest.mark.parametrize(
    "name",
    [
        "Back To The Beginning (Live)",
        "Gods Of Rock N Roll (Stripped Down Orchestral Mix) [feat. Steve Stevens] - Single",
        "Greatest Hits",
        "The Essential Ozzy Osbourne",
        "Live at Wembley '86",
        "Rolling in the Deep (Remixes) - EP",
        "Christmas Hits Playlist",
        "Karaoke Classics - Live",
    ],
)
def test_non_original_albums_are_rejected(name):
    assert album_is_original(name) is False


@pytest.mark.parametrize(
    "name",
    [
        "Patient Number 9",
        "No More Tears (30th Anniversary Expanded Edition)",
        "Crack Cocaine - Single",
        "Live Forever - Single",  # "Live" is part of the song's name, not a marker
        "Mixed Up",
        "25",
    ],
)
def test_original_albums_are_kept(name):
    assert album_is_original(name) is True


@pytest.mark.parametrize(
    "title",
    [
        "Rolling in the Deep (Remix) [Mixed]",
        "Ozzy Thanks The Fans (Live From Back To The Beginning)",
        "Crazy Train - Live",
        "Hello [Instrumental]",
        "Someone Like You (Karaoke Version)",
        "Song (Club Mix)",
    ],
)
def test_marked_tracks_are_rejected(title):
    assert track_rejection(itrack(1, title=title), artist_id=None, min_seconds=60) == "marker"


@pytest.mark.parametrize(
    "title",
    [
        "Live Forever",
        "Live and Let Die",
        "Mixed Up",
        "Hello",
        "Bohemian Rhapsody - Remastered 2011",  # a re-release: song_key merges it instead
        "Remix Your Mind",  # marker words outside brackets / " - " are part of the title
    ],
)
def test_real_titles_with_marker_words_are_kept(title):
    assert track_rejection(itrack(1, title=title), artist_id=None, min_seconds=60) is None


def test_short_tracks_are_rejected_but_unknown_length_is_kept():
    assert track_rejection(itrack(1, duration_ms=45_000), artist_id=None, min_seconds=60) == "short"
    assert track_rejection(itrack(1, duration_ms=60_000), artist_id=None, min_seconds=60) is None
    assert track_rejection(itrack(1, duration_ms=None), artist_id=None, min_seconds=60) is None


def test_another_artists_track_is_rejected_only_when_an_artist_is_given():
    theirs = itrack(1, artist_id=5)
    assert track_rejection(theirs, artist_id=OZZY, min_seconds=60) == "other_artist"
    assert track_rejection(theirs, artist_id=None, min_seconds=60) is None
    assert track_rejection(itrack(2, artist_id=OZZY), artist_id=OZZY, min_seconds=60) is None


def test_pick_originals_keeps_earliest_release_and_first_seen_order():
    tracks = [
        itrack(1, title="Crazy Train", release_date=date(2002, 1, 1)),  # compilation copy
        itrack(2, title="No More Tears", release_date=date(1991, 9, 17)),
        itrack(3, title="Crazy Train (2002 Remaster)", release_date=date(1980, 9, 20)),
        itrack(4, title="Crazy Train", release_date=None),  # unknown date counts as latest
        itrack(5, title="Mama, I'm Coming Home", release_date=date(1991, 9, 17)),
        itrack(6, title="Mama, I'm Coming Home", release_date=date(1991, 9, 17)),  # tie
    ]
    kept, rejected = pick_originals(tracks, artist_id=None, min_seconds=60)

    # one per song, in the order each song first appeared (popularity order survives)
    assert [t.itunes_track_id for t in kept] == [900_003, 900_002, 900_005]
    assert rejected == Counter()


def test_pick_originals_counts_duplicates_of_known_songs():
    known = {song_key("Artist", "Hello")}
    tracks = [
        itrack(1, title="Hello"),
        itrack(2, title="Hello (Live)"),
        itrack(3, title="Skit", duration_ms=30_000),
        itrack(4, title="Water Under the Bridge"),
    ]
    kept, rejected = pick_originals(tracks, artist_id=None, min_seconds=60, known_keys=known)

    assert [t.title for t in kept] == ["Water Under the Bridge"]
    assert rejected == Counter({"duplicate": 1, "marker": 1, "short": 1})
