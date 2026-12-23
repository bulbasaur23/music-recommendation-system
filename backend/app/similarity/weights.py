"""How much should each of the six parts count? (Task 12)

The score is a weighted average of the parts switched on (`index.PART_WEIGHTS`). This picks
weights on one half of the artists and judges them on the other half against the weights in
use, song by song. It is how today's weights were chosen over equal ones (2026-12-23).
The rules were fixed before any result was seen:

- rhythm, harmony and dynamics keep weight 1. The measurements reward genre and artist, not
  the same tempo or key, so they can't tell what those parts are worth to a listener;
- weights are chosen by their average relative gain on two measures: same genre among other
  artists, and finding the artist's other songs;
- of the candidates within half a percent of the best, the least lopsided wins;
- they pass only if both measures gain on the half never used to choose, with the whole 95%
  range above zero.

Every song is always ranked against the whole catalog; only the songs asked about are split.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import asdict
from itertools import product

import numpy as np

from app.db.models import FEATURE_GROUPS
from app.similarity.evaluate import (
    NAMES,
    EvalSongs,
    K,
    measure,
    per_song_agreement,
    per_song_recovery,
    resampled_range,
    top_rows,
)
from app.similarity.index import PART_WEIGHTS, SimilarityIndex

EQUAL: dict[str, int] = dict.fromkeys(FEATURE_GROUPS, 1)
CANDIDATES: list[dict[str, int]] = [
    EQUAL | {"timbre": timbre, "genre": genre, "clap": clap}
    for clap, timbre, genre in product((1, 2, 3, 4, 6, 8), (1, 2, 3, 4), (1, 2, 3))
]
_CLOSE = 0.005  # candidates this close to the best count as equally good


def halves(artists: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    """Rows to choose on and rows to test on. By artist, so no artist helps on both sides;
    by a hash of the name, so the split stays the same as the catalog grows."""
    side = np.array([hashlib.md5(a.encode()).digest()[0] % 2 for a in artists], dtype=np.int64)
    return np.flatnonzero(side == 0), np.flatnonzero(side == 1)


def paired_gain(before: np.ndarray, after: np.ndarray, artists: np.ndarray) -> dict[str, float]:
    """The mean change per song and its 95% range. Comparing each song with itself removes
    the big differences between songs, which two separate ranges would still contain."""
    change = after - before
    low, high = resampled_range(change, artists)
    return {"gain": float(change.mean()), "low": low, "high": high}


def _value(songs: EvalSongs, strict: np.ndarray, full: np.ndarray, rows: np.ndarray) -> np.ndarray:
    _, same_genre, _ = per_song_agreement(songs, strict, skip_artist=True, queries=rows)
    _, found, _ = per_song_recovery(songs, full, queries=rows)
    return np.array([same_genre.mean(), found.mean()])


def choose_weights(
    index: SimilarityIndex,
    songs: EvalSongs,
    *,
    k: int = K,
    today: dict[str, int] = PART_WEIGHTS,
) -> dict[str, object]:
    choose_on, test_on = halves(songs.artists)

    candidates = CANDIDATES if today in CANDIDATES else [*CANDIDATES, today]
    setups = {str(i): w for i, w in enumerate(candidates)}
    strict = top_rows(index, songs, setups, k=k, skip_artist=True, queries=choose_on)
    full = top_rows(index, songs, setups, k=k, queries=choose_on)
    scores = {name: _value(songs, strict[name], full[name], choose_on) for name in setups}
    base = np.maximum(scores[str(candidates.index(today))], 1e-9)
    value = {name: float((s / base).mean()) for name, s in scores.items()}
    best = max(value.values())
    good = [name for name in setups if value[name] >= best - _CLOSE]
    weights = setups[min(good, key=lambda name: (sum(setups[name].values()), -value[name]))]

    final = {"today": today, "weighted": weights, "only overall sound": {"clap": 1}}
    strict = top_rows(index, songs, final, k=k, skip_artist=True, queries=test_on)
    full = top_rows(index, songs, final, k=k, queries=test_on)
    per_song = {
        "genre": lambda name: per_song_agreement(songs, full[name], queries=test_on),
        "other_artists": lambda name: per_song_agreement(
            songs, strict[name], skip_artist=True, queries=test_on
        ),
        "recovery": lambda name: per_song_recovery(songs, full[name], queries=test_on),
    }
    names = np.array(songs.artists, dtype=object)
    results: dict[str, dict[str, object]] = {name: {} for name in final}
    gains = {}
    for key, of in per_song.items():
        for name in final:
            asked, values, chances = of(name)
            results[name][key] = asdict(measure(values, chances, names[asked]))
        asked, before, _ = of("today")
        gains[key] = paired_gain(before, of("weighted")[1], names[asked])
    return {
        "weights": dict(weights),
        "picked_on": len(choose_on),
        "tested_on": len(test_on),
        "gain_when_choosing": best - 1,
        "results": results,
        "gains": gains,
        "passes": bool(gains["other_artists"]["low"] > 0 and gains["recovery"]["low"] > 0),
    }


def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def weights_markdown(report: dict) -> str:
    total = sum(report["weights"].values())
    shares = ", ".join(
        f"{NAMES[g]} {w} ({w / total * 100:.0f}%)" for g, w in report["weights"].items()
    )
    lines = [
        "### Weights for the six parts",
        "",
        f"Chosen on {report['picked_on']:,} songs, tested on {report['tested_on']:,} songs by "
        "other artists, never used to choose.",
        "",
        f"**Weights:** {shares}.",
        "",
        "| On the test half | Same genre | Same genre, other artists only "
        "| Finds the artist's other songs |",
        "|---|---|---|---|",
    ]
    keys = ("genre", "other_artists", "recovery")
    for name, r in report["results"].items():
        lines.append(f"| {name} | {' | '.join(_pct(r[key]['score']) for key in keys)} |")
    gains = (report["gains"][key] for key in keys)
    shown = (
        f"{g['gain'] * 100:+.1f} points ({g['low'] * 100:+.1f} to {g['high'] * 100:+.1f})"
        for g in gains
    )
    verdict = (
        "**Pass:** on songs the weights never saw, both deciding measures gain, with their whole "
        "95% range above zero."
        if report["passes"]
        else "**Keep today's weights:** on songs the weights never saw, the 95% range of a "
        "deciding measure reaches zero or below."
    )
    return "\n".join([*lines, f"| weighted − today | {' | '.join(shown)} |", "", verdict]) + "\n"
