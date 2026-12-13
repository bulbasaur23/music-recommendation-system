---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Tonnetz

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_harmony`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
Chroma tells you *which* notes sound. The **Tonnetz** ("tone network", from Euler and Riemann's music theory) tells you how *related* they are. It's a lattice where moving one step is a perfect fifth, a minor third or a major third, the intervals that build chords. Harmonically related chords sit close together on it, so C major → G major is a short move, C major → F♯ major a long one.

## The maths (Harte et al., 2006)
Project each (L1-normalised) chroma frame onto 3 circles, one per interval, each giving an (x, y) coordinate. For pitch class p:

$$\phi_p = \Big[\, r_1 \sin\!\tfrac{7\pi p}{6},\ r_1 \cos\!\tfrac{7\pi p}{6},\ \ r_2 \sin\!\tfrac{3\pi p}{2},\ r_2 \cos\!\tfrac{3\pi p}{2},\ \ r_3 \sin\!\tfrac{2\pi p}{3},\ r_3 \cos\!\tfrac{2\pi p}{3} \Big]$$

with radii r = (1, 1, 0.5) for fifths, minor thirds and major thirds. The 6-D **tonal centroid** of a frame is the chroma-weighted average of these points. A consonant chord pulls the centroid far from the origin; a dissonant cluster averages out near the middle.

## In our code
Computed from the **key-rotated** chroma, so it's also key-invariant: mean + std of the 6 axes = 12 of the 38 harmony numbers.

## Exercise
Compute tonnetz for a C major triad and a C diminished triad (C–E♭–G♭). Which has the larger centroid magnitude?

## Connects to
- [[Chroma]]
- [[Feature Normalisation]]
- [[Key Estimation]]
