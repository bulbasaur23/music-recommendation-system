"""Does storing vectors at lower precision change recommendations? (Task 8c)

Run from backend/ against the database in MUSICREC_DATABASE_URL:

    uv run python scripts/precision_check.py simulate          # 32-bit vs simulated 16-bit CLAP
    uv run python scripts/precision_check.py snapshot top.json # save today's top-10 lists
    uv run python scripts/precision_check.py compare top.json  # database now vs the snapshot

Pass mark (spec 2026-12-16-task-8c-halfvec-clap-design): mean top-10 overlap >= 9.9/10
and an identical top-10 order more often than when one song leaves the catalog.
"""

import argparse
import itertools
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.audio.features import FEATURE_VERSION
from app.core.config import get_settings
from app.similarity.catalog import CatalogVectors, load_catalog
from app.similarity.index import FEATURE_GROUPS, SimilarityIndex
from app.similarity.stats import compute_stats

MIN_OVERLAP = 9.9
COMBOS = [c for r in range(1, 7) for c in itertools.combinations(FEATURE_GROUPS, r)]


def load() -> CatalogVectors:
    engine = create_engine(get_settings().database_url)
    with sessionmaker(engine)() as session:
        return load_catalog(session, FEATURE_VERSION)


def index(catalog: CatalogVectors) -> SimilarityIndex:
    return SimilarityIndex(catalog, compute_stats(catalog.groups))


def top10s(idx: SimilarityIndex, ids: list[int]) -> dict[str, dict[str, list[int]]]:
    return {
        "+".join(combo): {
            str(t): [n.track_id for n in idx.similar_to_track(t, combo, 10)] for t in ids
        }
        for combo in COMBOS
    }


def one_song_removed_baseline(catalog: CatalogVectors) -> float:
    """Share of queries whose top-9 stays identical when the last song leaves."""
    keep = np.arange(catalog.size - 1)
    smaller = replace(
        catalog,
        track_ids=catalog.track_ids[keep],
        song_keys=[catalog.song_keys[i] for i in keep],
        groups={g: m[keep] for g, m in catalog.groups.items()},
    )
    full, less = index(catalog), index(smaller)
    gone = int(catalog.track_ids[-1])
    ids = [int(t) for t in smaller.track_ids]
    same = 0
    for t in ids:
        x = [n.track_id for n in full.similar_to_track(t, FEATURE_GROUPS, 10) if n.track_id != gone]
        y = [n.track_id for n in less.similar_to_track(t, FEATURE_GROUPS, 10)]
        same += x[:9] == y[:9]
    return same / len(ids)


def score(before: dict, after: dict) -> tuple[float, float, list[tuple[str, float, float]]]:
    overlaps, same, per_combo = [], 0, []
    for combo, lists in before.items():
        o = [len(set(lists[t]) & set(after[combo][t])) for t in lists]
        s = sum(lists[t] == after[combo][t] for t in lists)
        overlaps += o
        same += s
        per_combo.append((combo, float(np.mean(o)), s / len(lists)))
    return float(np.mean(overlaps)), same / len(overlaps), sorted(per_combo, key=lambda r: r[1:])


def report(overlap: float, same: float, worst: list, baseline: float, searches: int) -> bool:
    print(f"{searches:,} searches ({len(COMBOS)} switch combinations)")
    print(f"mean top-10 overlap {overlap:.3f}/10 (pass >= {MIN_OVERLAP})")
    print(f"identical top-10 order {same:.1%} (pass > one-song-removed baseline {baseline:.1%})")
    for combo, o, s in worst[:5]:
        print(f"  worst: {combo:45s} overlap {o:.3f}, same order {s:.1%}")
    passed = overlap >= MIN_OVERLAP and same > baseline
    print("PASS" if passed else "FAIL")
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["simulate", "snapshot", "compare"])
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args(argv)
    catalog = load()
    ids = [int(t) for t in catalog.track_ids]
    print(f"{catalog.size} songs at FEATURE_VERSION {FEATURE_VERSION}")

    if args.command == "snapshot":
        baseline = one_song_removed_baseline(catalog)
        data = {"baseline": baseline, "top10": top10s(index(catalog), ids)}
        args.path.write_text(json.dumps(data), encoding="utf-8")
        print(f"saved {len(COMBOS) * len(ids):,} top-10 lists to {args.path}")
        return 0
    if args.command == "simulate":
        half = {
            g: m.astype(np.float16).astype(np.float32) if g == "clap" else m
            for g, m in catalog.groups.items()
        }
        before = top10s(index(catalog), ids)
        after = top10s(index(replace(catalog, groups=half)), ids)
        baseline = one_song_removed_baseline(catalog)
    else:
        data = json.loads(args.path.read_text(encoding="utf-8"))
        before, baseline = data["top10"], data["baseline"]
        after = top10s(index(catalog), ids)
        missing = set(next(iter(before.values()))) ^ {str(t) for t in ids}
        if missing:
            print(f"catalog changed since the snapshot ({len(missing)} songs differ); re-snapshot")
            return 2
    overlap, same, worst = score(before, after)
    return 0 if report(overlap, same, worst, baseline, len(COMBOS) * len(ids)) else 1


if __name__ == "__main__":
    sys.exit(main())
