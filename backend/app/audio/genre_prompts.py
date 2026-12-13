"""Text prompts for zero-shot genre classification with CLAP.

The labels are exactly the 18 iTunes seed genres (``app.itunes.genres``), so
zero-shot predictions can be checked against iTunes' own ``primaryGenreName``
(Task 12). Each label has several phrasings; their text embeddings are averaged
(prompt ensembling), because one wording alone is noisy ("metal" the material?).
"""

from app.itunes.genres import SEED_GENRES

GENRE_PROMPTS: dict[str, tuple[str, ...]] = {
    "Pop": ("pop music", "a catchy pop song", "a mainstream pop track with polished vocals"),
    "Rock": ("rock music", "a rock song with electric guitars and drums", "a classic rock track"),
    "Hip-Hop/Rap": ("hip hop music", "a rap song with a rapper over a beat", "a hip-hop track"),
    "R&B/Soul": ("r&b music", "a soul song with smooth vocals", "a contemporary R&B track"),
    "Electronic": ("electronic music", "a song made with synthesizers", "an electronic track"),
    "Dance": (
        "dance music",
        "an upbeat club dance track",
        "an EDM song with a four-on-the-floor beat",
    ),
    "Country": ("country music", "a country song with twangy guitar", "a Nashville country track"),
    "Jazz": ("jazz music", "a jazz piece with saxophone and swing", "an improvised jazz track"),
    "Classical": (
        "classical music",
        "an orchestral classical piece",
        "a classical piano or string piece",
    ),
    "Alternative": ("alternative music", "an indie alternative rock song", "an alternative track"),
    "Latin": ("latin music", "a reggaeton or latin pop song", "a song with latin rhythms"),
    "Reggae": (
        "reggae music",
        "a reggae song with offbeat guitar skank",
        "a Jamaican reggae track",
    ),
    "Blues": ("blues music", "a blues song with expressive guitar", "a twelve-bar blues track"),
    "Metal": (
        "heavy metal music",
        "a metal song with distorted guitars",
        "an aggressive metal track",
    ),
    "Singer/Songwriter": (
        "singer-songwriter music",
        "an acoustic song with a solo singer and guitar",
        "an intimate folk singer-songwriter track",
    ),
    "Soundtrack": (
        "film soundtrack music",
        "a cinematic movie score",
        "an epic orchestral soundtrack",
    ),
    "World": ("world music", "traditional folk music from around the world", "a world music track"),
    "K-Pop": ("k-pop music", "a Korean pop song", "a K-pop idol group track"),
}

GENRE_LABELS: tuple[str, ...] = tuple(GENRE_PROMPTS)

# Guard: the zero-shot labels must stay in sync with the catalog's seed genres
if set(GENRE_LABELS) != set(SEED_GENRES.values()):  # pragma: no cover - import-time check
    raise RuntimeError("GENRE_PROMPTS labels differ from SEED_GENRES")
