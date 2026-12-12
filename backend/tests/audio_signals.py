"""Synthetic test signals with KNOWN musical properties (real songs have no ground truth)."""

import numpy as np

SR = 22_050


def note_hz(midi: float) -> float:
    """MIDI note number -> frequency (A4 = 69 = 440 Hz; +12 = one octave)."""
    return 440.0 * 2 ** ((midi - 69) / 12)


def tone(freq: float, seconds: float, amp: float = 0.3, sr: int = SR) -> np.ndarray:
    """A note with a few harmonics (pure sines are unrealistically 'thin')."""
    t = np.arange(int(seconds * sr)) / sr
    y = sum((amp / h) * np.sin(2 * np.pi * freq * h * t) for h in (1, 2, 3))
    return y.astype(np.float32)


def chord(midis: list[int], seconds: float, amp: float = 0.2) -> np.ndarray:
    return sum(tone(note_hz(m), seconds, amp) for m in midis).astype(np.float32)


def progression(chords: list[list[int]], seconds_each: float = 2.0, repeats: int = 4) -> np.ndarray:
    parts = [chord(c, seconds_each) for c in chords] * repeats
    return np.concatenate(parts)


def transpose(chords: list[list[int]], semitones: int) -> list[list[int]]:
    return [[m + semitones for m in c] for c in chords]


# I-IV-V-I in C major (C4 = MIDI 60) and i-iv-v-i in A minor
C_MAJOR_PROGRESSION = [[60, 64, 67], [65, 69, 72], [67, 71, 74], [60, 64, 67]]
A_MINOR_PROGRESSION = [[57, 60, 64], [62, 65, 69], [64, 67, 71], [57, 60, 64]]


def click_track(bpm: float, seconds: float = 30.0, sr: int = SR) -> np.ndarray:
    """Short noise bursts on every beat: a metronome."""
    y = np.zeros(int(seconds * sr), dtype=np.float32)
    rng = np.random.default_rng(0)
    burst = (rng.standard_normal(256) * np.hanning(256) * 0.8).astype(np.float32)
    for beat in np.arange(0, seconds, 60.0 / bpm):
        i = int(beat * sr)
        y[i : i + burst.size] += burst[: y.size - i]
    return y


def white_noise(seconds: float, amp: float = 0.2, sr: int = SR) -> np.ndarray:
    rng = np.random.default_rng(1)
    return (rng.standard_normal(int(seconds * sr)) * amp).astype(np.float32)
