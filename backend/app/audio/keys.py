"""Key estimation with Krumhansl-Schmuckler key profiles.

Krumhansl & Kessler (1982) asked listeners how well each of the 12 pitch
classes "fits" after a key-establishing context. Correlating a song's average
chroma with all 24 rotations (12 tonics x major/minor) gives the most likely
key; the winning correlation is a measure of how clearly tonal the music is.
"""

from dataclasses import dataclass

import numpy as np

PITCH_CLASSES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


@dataclass(frozen=True)
class Key:
    tonic: int  # 0 = C ... 11 = B
    mode: str  # "major" | "minor"
    clarity: float  # Pearson correlation of the best match, in [-1, 1]

    @property
    def name(self) -> str:
        return f"{PITCH_CLASSES[self.tonic]} {self.mode}"


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom > 0 else 0.0


def estimate_key(chroma_mean: np.ndarray) -> Key:
    """chroma_mean: 12 values (C..B), e.g. a chromagram averaged over time."""
    best = Key(tonic=0, mode="major", clarity=-1.0)
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            # rotate the profile so its tonic sits at `tonic`
            r = _pearson(chroma_mean, np.roll(profile, tonic))
            if r > best.clarity:
                best = Key(tonic=tonic, mode=mode, clarity=r)
    return best
