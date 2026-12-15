"""iTunes genre IDs used to seed the catalog from per-genre Top Songs charts.

Verified 2026-12-12 against the US store RSS feed titles
("iTunes Store: Top Songs in <Genre>"). A chart's individual songs may carry
sub-genre labels (e.g. "Urbano latino" in Latin), which is expected.

SEED_GENRES is also the label set of the CLAP zero-shot genre feature (Task 5);
changing it changes a feature's size, so it stays fixed. The crawl reads only
CHART_GENRES: the catalog is English-language songs (user decision 2026-12-15),
so the Latin, K-Pop and World charts are not read.
"""

SEED_GENRES: dict[int, str] = {
    14: "Pop",
    21: "Rock",
    18: "Hip-Hop/Rap",
    15: "R&B/Soul",
    7: "Electronic",
    17: "Dance",
    6: "Country",
    11: "Jazz",
    5: "Classical",
    20: "Alternative",
    12: "Latin",
    24: "Reggae",
    2: "Blues",
    1153: "Metal",
    10: "Singer/Songwriter",
    16: "Soundtrack",
    19: "World",
    51: "K-Pop",
}

# Genres whose charts are mostly not sung in English (user decision 2026-12-15)
NON_ENGLISH_GENRES: frozenset[int] = frozenset({12, 51, 19})  # Latin, K-Pop, World

CHART_GENRES: dict[int, str] = {
    gid: name for gid, name in SEED_GENRES.items() if gid not in NON_ENGLISH_GENRES
}
