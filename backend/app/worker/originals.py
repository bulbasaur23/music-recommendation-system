"""Originals only (Task 8b): which albums and tracks deserve a place in the catalog.

Storage is the limit, so every near-duplicate (a remix, a live take, a DJ mix, a
karaoke version, a compilation copy) takes a slot from a different song. A marker
counts only where Apple puts release labels: inside (...) or [...], in a trailing
" - ..." suffix, or (for albums) as the whole name. So "Live Forever", "Live and
Let Die" and "Mixed Up" stay, while "Hello (Live)" and "Song - Club Mix" go.
Pure functions: no DB, no network.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable

from app.itunes.models import ItunesTrack
from app.similarity.catalog import song_key

# One release label, matched against a whole bracket group or " - " suffix (casefolded)
_NON_ORIGINAL = re.compile(
    r"live\b.*|.*\blive"  # starts or ends with "live": "Live at Wembley", "Apple Music Live"
    r"|.*\bremix.*"  # "Remix", "Remixed", "Club Remix", "Remixes"
    r"|(?:.*\s)?mix(?:ed)?"  # "Mixed", "Club Mix", "Stripped Down Orchestral Mix"
    r"|.*\b(?:dj mix|karaoke|instrumental|a cappella|commentary|interview|voice memo"
    r"|symphonic|orchestral)\b.*"  # re-recordings with an orchestra are not the original
    r"|.*\b(?:re-?record(?:ed|ing)|outtake|alternate take|rehearsal|unplugged)\b.*"
    # not Japanese "demo" (even, any-): "Always with Me (Itsumo Nando Demo)" is a title
    r"|(?!(?:.*\s)?(?:itsu|nan|nando|dare|doko|sore|ikura) demo$)"
    r"(?:.*\s)?demos?(?: (?:version|recording|take|tape))?(?:,? (?:19|20)\d{2})?"
    # concerts named only by the place: "Glastonbury 1994"
    r"|(?:.*\s)?(?:glastonbury|woodstock|coachella|lollapalooza|montreux|wembley"
    r"|royal albert hall|madison square garden|red rocks)(?: (?:19|20)\d{2})?"
)
# Recorded talk: "Conversation with Ed Sciaky, Philadelphia, June 18, 1976". The year is what
# sets it apart from songs ("A Conversation with Death")
_SPOKEN = re.compile(r"(?:an? |the )?(?:conversation|interview) with .+\b(?:19|20)\d{2}\b.*")
# Whole album names that are compilations or live recordings, never new songs
_NON_ORIGINAL_ALBUM = re.compile(
    r".*\b(?:greatest hits|best of|the essential|essentials|collection|anthology"
    r"|tribute|sessions|playlist)\b.*"
    r"|live\s(?:at|from|in|on)\s.+"
    r"|.*\b(?:apple music|amazon music|spotify|itunes|mtv|bbc(?: radio \d)?) live\b.*"
)  # live series by name: titles ending in "Live" are usually real ("Long Live")
_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-"})  # en/em dash: "Song \u2013 Live"
# What joins artists in a credit: "A & B", "A, B & C", "A x B", "A feat. B", "A with B"
_JOIN = r"(?:,|&|\+|/|\bx\b|\band\b|\bvs\.?|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b)"


def _bracketed(name: str) -> list[str]:
    """What each bracket holds, without the brackets inside it, which count on their own:
    "((Edit) Live at X)" -> "edit", "live at x". Nothing inside a "from ..." bracket counts:
    that names a source."""
    found: list[str] = []
    open_groups: list[str] = []
    for ch in name:
        if ch in "([":
            open_groups.append("")
        elif ch in ")]" and open_groups:
            group = open_groups.pop().strip()
            if not any(outer.lstrip().startswith("from ") for outer in open_groups):
                found.append(group)
        elif open_groups:
            open_groups[-1] += ch
    return found


def _labels(name: str) -> list[str]:
    """The places a release label can sit: bracket contents and " - " suffixes (which
    also reach into brackets: "(226 bpm - Live from ...)"). En/em dashes count as " - "."""
    folded = " ".join(name.casefold().translate(_DASHES).split())
    labels = _bracketed(folded) + folded.split(" - ")[1:]
    return [label.strip() for label in labels if label.strip()]


def _has_marker(name: str) -> bool:
    """A label names another version of the song. "From ..." labels name a source
    instead (Theme (From "Live and Let Die"), Air (From Orchestral Suite No. 3)), and
    "Original Mix" is often a dance track's only release, so neither is a marker."""
    return any(
        not label.startswith("from ") and label != "original mix" and _NON_ORIGINAL.fullmatch(label)
        for label in _labels(name)
    )


def _fold(text: str) -> str:
    """Casefold, drop accents and invisible characters: "JAŸ-Z" == "jay-z"."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = (ch for ch in decomposed if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join("".join(kept).casefold().split())


def credits_artist(credit: str, name: str) -> bool:
    """Is `name` one of several artists credited in `credit`?

    True for "Eslabon Armado & Peso Pluma" / "Peso Pluma". A single-name credit is
    never a joint credit, even if it reads exactly like `name`: that is a different
    account (Apple has look-alike profiles), so the id decides those.
    """
    credit, name = _fold(credit), _fold(name)
    if not name or credit == name:
        return False
    pattern = rf"(?:^|{_JOIN})\s*{re.escape(name)}\s*(?={_JOIN}|$)"
    return re.search(pattern, credit) is not None


def is_by_artist(row_artist_id: int | None, credit: str, artist_id: int, name: str | None) -> bool:
    """Filed under the artist's id, or a joint credit that names them."""
    return row_artist_id == artist_id or (name is not None and credits_artist(credit, name))


def album_is_original(name: str) -> bool:
    """False for live albums, remix/DJ-mix releases and compilations."""
    folded = " ".join(name.casefold().split())
    without_suffix = folded.split(" - ")[0].strip()  # "X - Single" / "X - EP"
    if _NON_ORIGINAL_ALBUM.fullmatch(without_suffix):
        return False
    return not _has_marker(name)


def _non_latin_letter(ch: str) -> bool:
    """A letter from a script other than Latin (Hangul, Devanagari, Cyrillic, CJK...).
    Accented Latin ("é", "ð") is Latin; digits, punctuation and symbols are no script."""
    return ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN")


def is_latin_script(*texts: str) -> bool:
    return not any(_non_latin_letter(ch) for text in texts for ch in text)


def title_rejection(title: str, artist: str) -> str | None:
    """Why the names alone rule a song out, or None."""
    if not is_latin_script(title, artist):
        return "script"  # English-only catalog: a non-Latin title or artist isn't English
    if _has_marker(title):
        return "marker"
    if _SPOKEN.fullmatch(" ".join(title.casefold().split())):
        return "spoken"
    return None


def track_rejection(
    track: ItunesTrack, artist_id: int | None, min_seconds: int, artist_name: str | None = None
) -> str | None:
    """Why this track is not an original we want, or None if it is.

    "other_artist" only when the caller knows whose songs it asked for: Apple's
    artist lookups also return features on other artists' songs ("Beyoncé - Ego
    [feat. Kanye West]" came back for Kanye). Joint credits naming the artist count.
    """
    if artist_id is not None and not is_by_artist(
        track.artist_id, track.artist, artist_id, artist_name
    ):
        return "other_artist"
    if reason := title_rejection(track.title, track.artist):
        return reason
    if track.duration_ms is not None and track.duration_ms < min_seconds * 1000:
        return "short"  # intros, skits, "thanks the fans"
    return None


def pick_originals(
    tracks: Iterable[ItunesTrack],
    *,
    artist_id: int | None,
    min_seconds: int,
    known_keys: Collection[str] = (),
    artist_name: str | None = None,
) -> tuple[list[ItunesTrack], Counter[str]]:
    """Filter to originals, one per song, in the order each song first appeared.

    Within one song the earliest release wins (the original album rather than a
    later compilation); an unknown date counts as latest; ties go to the lower id.
    Songs whose key is in `known_keys` (already in the catalog) are dropped.
    """
    rejected: Counter[str] = Counter()
    best: dict[str, ItunesTrack] = {}  # insertion order = first appearance
    for track in tracks:
        reason = track_rejection(track, artist_id, min_seconds, artist_name)
        if reason:
            rejected[reason] += 1
            continue
        key = song_key(track.artist, track.title)
        if key in known_keys:
            rejected["duplicate"] += 1
            continue
        current = best.get(key)
        if current is None or _release_order(track) < _release_order(current):
            best[key] = track  # replacing a value keeps the key's original position
    return list(best.values()), rejected


def _release_order(track: ItunesTrack) -> tuple[bool, object, int]:
    return (track.release_date is None, track.release_date or 0, track.itunes_track_id)
