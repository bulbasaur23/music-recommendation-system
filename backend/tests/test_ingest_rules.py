"""Catalog rules for songs visitors ask for (Task 9): the crawl's rules, plus genre."""

import pytest

from app.ingest.rules import catalog_rejection
from tests.ingest_fakes import itrack


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"itunes_genre": "K-Pop"}, "genre"),
        ({"itunes_genre": "Música Mexicana"}, "genre"),  # accents and case don't matter
        ({"itunes_genre": "URBANO LATINO"}, "genre"),
        ({"itunes_genre": "Worldwide"}, "genre"),
        ({"itunes_genre": "Pop"}, None),
        ({"itunes_genre": "Latin Jazz"}, None),  # only whole genre names, not words in them
        ({"itunes_genre": None}, None),  # Apple left it out: the other rules still apply
        ({"title": "Song (Live)"}, "marker"),
        ({"duration_ms": 45_000}, "short"),
        ({"title": "봄날"}, "script"),  # Hangul
        ({"album": "Greatest Hits"}, "album"),  # final review I4: the crawl's album rules
        ({"album": "Live at Wembley"}, "album"),
        ({"album": "21"}, None),
    ],
)
def test_catalog_rejection(overrides, reason):
    assert catalog_rejection(itrack(1, **overrides), min_seconds=60) == reason
