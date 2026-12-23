"""How good are the matches? Offline measurements over the whole catalog (Task 12).

Nobody has labelled which songs "sound alike", so three stand-ins are used, each next to
what picking songs at random would score:

- genre agreement (precision@k): the share of a song's k matches with the same Apple genre.
  Apple's label is never an input to the ranking, so this is an outside check. It is also
  measured without the artist's own songs: an artist's songs share genre AND production, so
  finding them is easy and would flatter the result (the "artist effect").
- artist recovery (hit rate@k): how often at least one other song by the artist comes up.
- the CLAP model's genre guess against Apple's label (zero-shot accuracy).

Plus reach: how much of the catalog is ever recommended to anyone.

Ranges are 95% bootstrap intervals that resample ARTISTS, not songs: ten songs by one
artist are closer to one opinion than to ten.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

import numpy as np

from app.audio.genre_prompts import GENRE_LABELS
from app.db.models import FEATURE_GROUPS
from app.similarity.index import SimilarityIndex

K = 10  # what the site shows
MIN_GENRE_SONGS = 20  # a genre with fewer songs says little on its own
MIN_SONGS = 3
_SPARE = 40  # candidates looked at beyond k, for other releases of one song
_RESAMPLES = 1000

_NAMES = {g: "overall sound" if g == "clap" else g for g in FEATURE_GROUPS}


@dataclass(frozen=True)
class EvalSongs:
    """What is known about each index row besides its sound."""

    keys: list[str]  # song_key: other releases of one song share it
    genres: list[str | None]  # Apple's primary genre
    artists: list[str]


@dataclass(frozen=True)
class Measure:
    score: float
    low: float  # 95% range
    high: float
    chance: float  # the same measurement for random picks
    songs: int  # how many songs were asked about


def _codes(values: Sequence[str | None]) -> np.ndarray:
    """Equal values -> equal numbers; None -> -1."""
    seen: dict[str, int] = {}
    return np.array([-1 if v is None else seen.setdefault(v, len(seen)) for v in values])


def top_rows(
    index: SimilarityIndex,
    songs: EvalSongs,
    setups: Mapping[str, Sequence[str]],
    *,
    k: int = K,
    skip_artist: bool = False,
    batch: int = 256,
) -> dict[str, np.ndarray]:
    """Each song's k best rows (n, k), -1 where there are fewer, for every setup (a name and
    the parts switched on). Same rules as `SimilarityIndex.similar_to_track`: never the song
    itself, never two releases of one song, equal scores by track id."""
    n = index.size
    keys, artists = _codes(songs.keys), _codes(songs.artists)
    out = {name: np.full((n, k), -1, dtype=np.int64) for name in setups}
    for start in range(0, n, batch):
        rows = np.arange(start, min(start + batch, n))
        cosines = {g: index.matrix(g)[rows] @ index.matrix(g).T for g in FEATURE_GROUPS}
        barred = keys[rows, None] == keys[None, :]
        if skip_artist:
            barred |= artists[rows, None] == artists[None, :]
        for name, groups in setups.items():
            scores = sum(cosines[g] for g in groups) / len(groups)
            scores[barred] = -np.inf
            for i, row in enumerate(rows):
                out[name][row] = _walk(scores[i], keys, k)
    return out


def _walk(scores: np.ndarray, keys: np.ndarray, k: int) -> np.ndarray:
    """The k best rows, best first, one per song key; -1 when they run out."""
    n = len(scores)
    for pool in (min(k + _SPARE, n), n):
        rows = np.argpartition(-scores, pool - 1)[:pool] if pool < n else np.arange(n)
        rows = rows[np.lexsort((rows, -scores[rows]))]  # rows are in track-id order
        rows = rows[np.isfinite(scores[rows])]
        _, first = np.unique(keys[rows], return_index=True)
        picked = rows[np.sort(first)][:k]
        if len(picked) == k:
            return picked
    return np.concatenate([picked, np.full(k - len(picked), -1, dtype=np.int64)])


def _measure(values: np.ndarray, chances: np.ndarray, artists: np.ndarray) -> Measure:
    """The mean over songs, with a range from resampling whole artists."""
    if len(values) == 0:
        return Measure(0.0, 0.0, 0.0, 0.0, 0)
    _, group = np.unique(artists, return_inverse=True)
    sums, counts = np.bincount(group, weights=values), np.bincount(group)
    draws = np.random.default_rng(0).integers(0, len(sums), (_RESAMPLES, len(sums)))
    means = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return Measure(
        float(values.mean()), float(low), float(high), float(chances.mean()), len(values)
    )


def _per_song_agreement(
    songs: EvalSongs, rows: np.ndarray, skip_artist: bool
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(asked rows, share of matches in the same genre, that share for random picks)."""
    genres, artists, keys = _codes(songs.genres), _codes(songs.artists), _codes(songs.keys)
    _, one_each = np.unique(keys, return_index=True)  # random picks: one release per song too
    asked, shares, chances = [], [], []
    for i in np.flatnonzero(genres >= 0):
        listed = rows[i][rows[i] >= 0]
        allowed = one_each[keys[one_each] != keys[i]]
        if skip_artist:
            allowed = allowed[artists[allowed] != artists[i]]
        if len(listed) == 0 or len(allowed) == 0:
            continue
        asked.append(i)
        shares.append(np.mean(genres[listed] == genres[i]))
        chances.append(np.mean(genres[allowed] == genres[i]))
    return np.array(asked, dtype=np.int64), np.array(shares), np.array(chances)


def genre_agreement(songs: EvalSongs, rows: np.ndarray, *, skip_artist: bool = False) -> Measure:
    asked, shares, chances = _per_song_agreement(songs, rows, skip_artist)
    return _measure(shares, chances, _codes(songs.artists)[asked])


def agreement_by_genre(
    songs: EvalSongs, rows: np.ndarray, *, skip_artist: bool, min_songs: int
) -> list[dict[str, object]]:
    """The same per genre, best first; genres with fewer than `min_songs` are left out."""
    asked, shares, chances = _per_song_agreement(songs, rows, skip_artist)
    names = np.array([songs.genres[i] for i in asked], dtype=object)
    table = [
        {
            "genre": str(name),
            "songs": int((names == name).sum()),
            "score": float(shares[names == name].mean()),
            "chance": float(chances[names == name].mean()),
        }
        for name in sorted(set(names))
        if (names == name).sum() >= min_songs
    ]
    return sorted(table, key=lambda g: -float(g["score"]))


def artist_recovery(songs: EvalSongs, rows: np.ndarray, *, k: int = K) -> Measure:
    """Over songs whose artist has another song: is at least one of them in the k matches?"""
    artists, keys = _codes(songs.artists), _codes(songs.keys)
    distinct = len(set(songs.keys))
    songs_of: dict[int, set[int]] = {}
    for a, key in zip(artists, keys, strict=True):
        songs_of.setdefault(int(a), set()).add(int(key))
    asked, hits, chances = [], [], []
    for i, a in enumerate(artists):
        others = len(songs_of[int(a)] - {int(keys[i])})
        if not others:
            continue
        listed = rows[i][rows[i] >= 0]
        asked.append(i)
        hits.append(float((artists[listed] == a).any()))
        pool = distinct - 1
        draws = np.arange(min(k, pool))
        missed = np.clip((pool - others - draws) / (pool - draws), 0, 1)
        chances.append(1 - float(np.prod(missed)))
    return _measure(np.array(hits), np.array(chances), artists[asked])


def reach(rows: np.ndarray, n: int) -> dict[str, float | int]:
    """How much of the catalog is ever recommended, and how often the most frequent song is."""
    counts = np.bincount(rows[rows >= 0], minlength=n)
    return {"ever_recommended": float((counts > 0).mean()), "most_often": int(counts.max())}


def genre_guess(scores: np.ndarray, genres: Sequence[str | None]) -> dict[str, float | int]:
    """The model's 18 genre scores against Apple's label, for songs labelled with one of the 18."""
    known = [i for i, g in enumerate(genres) if g in GENRE_LABELS]
    if not known:
        return {"songs": 0, "first_guess": 0.0, "in_first_three": 0.0, "always_commonest": 0.0}
    truth = np.array([GENRE_LABELS.index(genres[i]) for i in known])
    order = np.argsort(-np.asarray(scores)[known], axis=1, kind="stable")
    return {
        "songs": len(known),
        "first_guess": float((order[:, 0] == truth).mean()),
        "in_first_three": float((order[:, :3] == truth[:, None]).any(axis=1).mean()),
        "always_commonest": Counter(truth.tolist()).most_common(1)[0][1] / len(known),
    }


def evaluate(
    index: SimilarityIndex,
    songs: EvalSongs,
    genre_scores: np.ndarray,
    *,
    k: int = K,
    min_genre_songs: int = MIN_GENRE_SONGS,
) -> dict[str, object]:
    """Everything above, as plain JSON-ready numbers."""
    if index.size < MIN_SONGS:
        raise ValueError(f"too few songs to evaluate: {index.size}")
    setups: dict[str, Sequence[str]] = {"all six": FEATURE_GROUPS}
    setups |= {f"only {_NAMES[g]}": (g,) for g in FEATURE_GROUPS}
    setups |= {
        f"without {_NAMES[g]}": [x for x in FEATURE_GROUPS if x != g] for g in FEATURE_GROUPS
    }
    ranked = top_rows(index, songs, setups, k=k)
    strict = top_rows(index, songs, setups, k=k, skip_artist=True)
    return {
        "songs": index.size,
        "artists": len(set(songs.artists)),
        "k": k,
        "genre_agreement": {s: asdict(genre_agreement(songs, r)) for s, r in ranked.items()},
        "genre_agreement_other_artists": {
            s: asdict(genre_agreement(songs, r, skip_artist=True)) for s, r in strict.items()
        },
        "artist_recovery": {s: asdict(artist_recovery(songs, r, k=k)) for s, r in ranked.items()},
        "by_genre": agreement_by_genre(
            songs, strict["all six"], skip_artist=True, min_songs=min_genre_songs
        ),
        "genre_guess": genre_guess(genre_scores, songs.genres),
        "reach": reach(ranked["all six"], index.size),
    }


def _pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def to_markdown(report: dict) -> str:
    """The report as tables, for the run's page on GitHub."""
    k = report["k"]
    lines = [
        f"### Match quality: {report['songs']:,} songs by {report['artists']:,} artists",
        "",
        f"Each song's {k} matches. Ranges are 95%, resampling artists.",
        "",
        "| Parts on | Same genre | Same genre, other artists only "
        "| Finds the artist's other songs |",
        "|---|---|---|---|",
    ]
    sections = ("genre_agreement", "genre_agreement_other_artists", "artist_recovery")
    for setup in report["genre_agreement"]:
        cells = (report[s][setup] for s in sections)
        shown = (f"{_pct(m['score'])} ({_pct(m['low'])}–{_pct(m['high'])})" for m in cells)
        lines.append(f"| {setup} | {' | '.join(shown)} |")
    chances = (f"{report[s]['all six']['chance'] * 100:.1f}%" for s in sections)
    lines += [f"| by chance | {' | '.join(chances)} |", ""]
    lines += [
        "| Genre (other artists only) | Songs | Same genre | By chance |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {g['genre']} | {g['songs']} | {_pct(g['score'])} | {_pct(g['chance'])} |"
        for g in report["by_genre"]
    ]
    guess, spread = report["genre_guess"], report["reach"]
    lines += [
        "",
        f"The model's genre guess matches Apple's label for {_pct(guess['first_guess'])} of "
        f"{guess['songs']:,} songs ({_pct(guess['in_first_three'])} within its first three); "
        f"always saying the commonest genre would score {_pct(guess['always_commonest'])}.",
        "",
        f"{_pct(spread['ever_recommended'])} of the catalog appears in at least one song's "
        f"matches; the most frequent song appears {spread['most_often']} times.",
    ]
    return "\n".join(lines) + "\n"
