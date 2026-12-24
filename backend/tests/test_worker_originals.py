"""Originals-only filter (Task 8b): real titles from the iTunes recon, no DB or network."""

from collections import Counter
from datetime import date

import pytest

from app.similarity.catalog import song_key
from app.worker.originals import (
    album_is_original,
    credits_artist,
    pick_originals,
    track_rejection,
)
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
        "Apple Music Live",  # seen live 2026-12-15: 11 Elton John live tracks got through
        "One Wish (For Christmas) - The Voice of Whitney Symphonic - EP",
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
        "Live Through This",  # a studio album
        "Alive",
        "Long Live",  # review: albums ending in "Live" are usually real titles
        "Let Me Live",
        "Born To Live",
        "We Live - Single",
        "Opus (Original Mix) - Single",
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
        "Song (Original Club Mix)",  # only the exact label "original mix" is exempt
        "Song (Original Mix Instrumental)",  # an instrumental, whatever else it says
        "Your Song (Apple Music Live)",
        "One Wish (For Christmas) [The Voice of Whitney Symphonic]",
        "Hey Jude (Orchestral Version)",
        "Giant Steps (226 bpm \u2013 Live from The Tiberi Tapes)",  # seen live 2026-12-16
        # all found in the live catalog, 2026-12-23
        "Eye of the Beholder (January 1988 Demo)",
        "Not Ready to Make Nice (Demo Version)",
        "Take Me (Davlen Demo)",
        "Running with the Wolves (Hunting Demo)",
        "Kiss You All Over (Rerecorded)",
        "Kiss You All Over (Re-Recorded Version)",
        "Forever (Glastonbury 1994)",  # a festival set, without the word "live"
        "Oklahoma (Piano/Vocal Demo, 1975)",
        "Idiot Wind ((Edit) Live at Tully Gymnasium, Florida, 1976)",  # brackets in brackets
        "Song [Bonus Track (Live)]",
        "Song (Alternate Take)",
        "Song - Outtake",
        "Crazy Train \u2013 Live",  # en dash instead of " - "
        "Paranoid \u2014 Live at Wembley",  # em dash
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
        "Alive (Oliver Heldens Edit)",  # "alive" is not the word "live"
        "Symphony No. 5",
        "(Can't Live Without Your) Love and Affection",  # review: a #1 hit
        'Theme (From "Live and Let Die")',  # "From ..." names a source, not a version
        "Main Theme - From Live Free or Die Hard",
        "Air (From Orchestral Suite No. 3 in D Major, BWV 1068)",
        "Strobe (Original Mix)",  # user: often a dance track's only version
        "Giant Steps [Remastered 2026]",  # user: remasters stay, song_key merges copies
        "Victim of Changes (Original 1976 Masters)",
        "Hold On \u2013 Radio Edit",  # a dash label that names no other version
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


# ------------------------------------------------------------ collaborations


@pytest.mark.parametrize(
    ("credit", "name"),
    [
        ("Eslabon Armado & Peso Pluma", "Peso Pluma"),
        ("KAROL G & Peso Pluma", "Peso Pluma"),
        ("KIDS SEE GHOSTS, Kanye West & Kid Cudi", "Kanye West"),
        ("Kanye West & Lil Pump", "Kanye West"),
        ("Beyoncé & Shakira", "Beyonce"),  # accents folded
        ("Drake x Future", "Future"),
        ("Bad Bunny feat. Drake", "drake"),
        ("Earth, Wind & Fire & The Emotions", "Earth, Wind & Fire"),
        ("JAŸ-Z & Kanye West", "JAY-Z"),
    ],
)
def test_joint_credits_name_the_artist(credit, name):
    assert credits_artist(credit, name) is True


@pytest.mark.parametrize(
    ("credit", "name"),
    [
        ("Beyoncé", "Kanye West"),  # a feature in the title is not a credit
        ("Peso Pluma", "Peso Pluma"),  # a single-name credit is never a "joint" credit
        ("\u200eThe \u200eWeeknd \u200e", "The Weeknd"),  # look-alike profile
        ("Futures & Options", "Future"),  # whole names only
        ("Sunday Service Choir", "Kanye West"),
    ],
)
def test_other_credits_do_not(credit, name):
    assert credits_artist(credit, name) is False


def test_a_joint_song_filed_under_the_other_artists_id_counts_for_both():
    joint = itrack(1, title="Ella Baila Sola", artist="Eslabon Armado & Peso Pluma", artist_id=1)
    assert track_rejection(joint, artist_id=2, min_seconds=60, artist_name="Peso Pluma") is None
    assert track_rejection(joint, artist_id=1, min_seconds=60, artist_name="Eslabon Armado") is None


def test_a_feature_on_someone_elses_song_is_not_the_artists_song():
    ego = itrack(1, title="Ego (Remix) [feat. Kanye West]", artist="Beyoncé", artist_id=1419227)
    reason = track_rejection(ego, artist_id=2715720, min_seconds=60, artist_name="Kanye West")
    assert reason == "other_artist"


def test_a_look_alike_profile_is_rejected():
    fake = itrack(1, artist="The Weeknd", artist_id=6791230700)  # name already cleaned
    real = 479756766
    assert track_rejection(fake, artist_id=real, min_seconds=60, artist_name="The Weeknd") == (
        "other_artist"
    )


def test_pick_originals_keeps_joint_songs_of_the_artist():
    tracks = [
        itrack(1, title="Ella Baila Sola", artist="Eslabon Armado & Peso Pluma", artist_id=7),
        itrack(2, title="TULUM", artist="Peso Pluma & Grupo Frontera", artist_id=8),
        itrack(3, title="Ego", artist="Beyoncé", artist_id=9),
    ]
    kept, rejected = pick_originals(tracks, artist_id=8, min_seconds=60, artist_name="Peso Pluma")
    assert [t.title for t in kept] == ["Ella Baila Sola", "TULUM"]
    assert rejected == Counter({"other_artist": 1})


# ------------------------------------------------------------- English only


@pytest.mark.parametrize(
    ("title", "artist"),
    [
        ("너랑 나 (YOU&I)", "IU"),  # Korean
        ("Pukaro Naam Baba Ka Pukaro", "नुसरत फ़तह अली ख़ान"),  # Devanagari artist
        ("Катюша", "Artist"),  # Cyrillic
        ("夜に駆ける", "YOASOBI"),  # Japanese
        ("Song", "عمرو دياب"),  # Arabic
    ],
)
def test_titles_or_artists_in_a_non_latin_script_are_rejected(title, artist):
    track = itrack(1, title=title, artist=artist)
    assert track_rejection(track, artist_id=None, min_seconds=60) == "script"


@pytest.mark.parametrize(
    ("title", "artist"),
    [
        ("Crazy in Love", "Beyoncé"),  # accents are Latin script
        ("Señorita", "Shawn Mendes & Camila Cabello"),
        ("1999", "Prince"),
        ("Mr. Brightside", "The Killers"),
        ("Guðrún", "Hildur Guðnadóttir"),  # Icelandic letters are Latin too
        ("♥ Love ♥", "Artist"),  # symbols are not a script
    ],
)
def test_latin_script_titles_are_kept(title, artist):
    assert track_rejection(itrack(1, title=title, artist=artist), None, 60) is None


@pytest.mark.parametrize(
    "title",
    [
        "Conversation with Ed Sciaky, Philadelphia, June 18, 1976",  # Billy Joel, seen live
        "Interview with John Lennon (1980)",
    ],
)
def test_recorded_talk_is_rejected(title):
    assert track_rejection(itrack(1, title=title), None, 60) == "spoken"


@pytest.mark.parametrize(
    "title",
    [
        "A Conversation with Death",  # a folk song
        "Interview",
        "Conversations with Myself",
        "Demolition Man",
        "Song (Democracy)",
        # "demo" is also Japanese for "even/any-": this is the song's own title (Spirited Away)
        "Always with Me (Itsumo Nando Demo)",
        "Itsu Demo Dare Demo - Dare Demo",
        "Woodstock",
        "Goodbye Glastonbury",
        "Tainted Love (1976 Recording)",
        "Mary's Boy Child / Oh My Lord (Bonus Track (2007 Remastered Version))",
        "Ghost Town (Single Version [2021 Remaster])",
        'Air (From "Suite (Live and Let Die)")',
        "But Not for Me (1950 Version)",
        "Silent Night (Piano Version)",
        "Still, Still, Still (Arr. for Choir & Orchestra by Mack Wilberg)",
    ],
)
def test_songs_that_only_look_like_talk_demos_or_festivals_are_kept(title):
    assert track_rejection(itrack(1, title=title), None, 60) is None
