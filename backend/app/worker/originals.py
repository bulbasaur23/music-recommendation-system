"""Originals only (Task 8b): which albums and tracks deserve a place in the catalog.

Storage is the limit, so every near-duplicate (a remix, a live take, a DJ mix, a
karaoke version, a compilation copy) takes a slot from a different song. A marker
counts only where Apple puts release labels: inside (...) or [...], in a trailing
" - ..." suffix, or (for albums) as the whole name. So "Live Forever", "Live and
Let Die" and "Mixed Up" stay, while "Hello (Live)" and "Song - Club Mix" go.
Pure functions: no DB, no network.
"""

import re
from collections import Counter
from collections.abc import Collection, Iterable

from app.itunes.models import ItunesTrack
from app.similarity.catalog import song_key

# One release label, matched against a whole bracket group or " - " suffix (casefolded)
_NON_ORIGINAL = re.compile(
    r"live(?:\s(?:at|from|in|on)\s.+)?"  # "Live", "Live at Wembley"
    r"|.*\bremix.*"  # "Remix", "Remixed", "Club Remix", "Remixes"
    r"|(?:.*\s)?mix(?:ed)?"  # "Mixed", "Club Mix", "Stripped Down Orchestral Mix"
    r"|.*\b(?:dj mix|karaoke|instrumental|a cappella|commentary|interview|voice memo)\b.*"
)
# Whole album names that are compilations or live recordings, never new songs
_NON_ORIGINAL_ALBUM = re.compile(
    r".*\b(?:greatest hits|best of|the essential|essentials|collection|anthology"
    r"|tribute|sessions|playlist)\b.*"
    r"|live\s(?:at|from|in|on)\s.+"
)
_BRACKET = re.compile(r"\(([^)]*)\)|\[([^\]]*)\]")


def _labels(name: str) -> list[str]:
    """The places a release label can sit: bracket contents and " - " suffixes."""
    folded = " ".join(name.casefold().split())
    labels = [(m.group(1) or m.group(2) or "").strip() for m in _BRACKET.finditer(folded)]
    labels += [part.strip() for part in folded.split(" - ")[1:]]
    return [label for label in labels if label]


def _has_marker(name: str) -> bool:
    return any(_NON_ORIGINAL.fullmatch(label) for label in _labels(name))


def album_is_original(name: str) -> bool:
    """False for live albums, remix/DJ-mix releases and compilations."""
    folded = " ".join(name.casefold().split())
    without_suffix = folded.split(" - ")[0].strip()  # "X - Single" / "X - EP"
    if _NON_ORIGINAL_ALBUM.fullmatch(without_suffix):
        return False
    return not _has_marker(name)


def track_rejection(track: ItunesTrack, artist_id: int | None, min_seconds: int) -> str | None:
    """Why this track is not an original we want, or None if it is.

    "other_artist" only when the caller knows whose songs it asked for (Apple's
    artist lookups can include other artists' tracks).
    """
    if artist_id is not None and track.artist_id != artist_id:
        return "other_artist"
    if _has_marker(track.title):
        return "marker"
    if track.duration_ms is not None and track.duration_ms < min_seconds * 1000:
        return "short"  # intros, skits, "thanks the fans"
    return None


def pick_originals(
    tracks: Iterable[ItunesTrack],
    *,
    artist_id: int | None,
    min_seconds: int,
    known_keys: Collection[str] = (),
) -> tuple[list[ItunesTrack], Counter[str]]:
    """Filter to originals, one per song, in the order each song first appeared.

    Within one song the earliest release wins (the original album rather than a
    later compilation); an unknown date counts as latest; ties go to the lower id.
    Songs whose key is in `known_keys` (already in the catalog) are dropped.
    """
    rejected: Counter[str] = Counter()
    best: dict[str, ItunesTrack] = {}  # insertion order = first appearance
    for track in tracks:
        reason = track_rejection(track, artist_id, min_seconds)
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
