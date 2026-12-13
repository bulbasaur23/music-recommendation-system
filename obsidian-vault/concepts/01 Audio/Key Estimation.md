---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Key Estimation

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/keys.py`
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
In a song in C major, C, E and G are heard a lot; F♯ rarely. Music psychologists measured exactly how strongly each pitch class "belongs" in a key. Correlate a song's chroma with those expectations for all 24 keys, and the best match is the song's key.

## The maths (Krumhansl–Schmuckler)
Krumhansl & Kessler (1982) asked listeners to rate how well each pitch fits after a key-establishing context. That gave two 12-value **key profiles**:

```
major: 6.35 2.23 3.48 2.33 4.38 4.09 2.52 5.19 2.39 3.66 2.29 2.88
minor: 6.33 2.68 3.52 5.38 2.60 3.53 2.54 4.75 3.98 2.69 3.34 3.17
        C    C#   D    D#   E    F    F#   G    G#   A    A#   B   (for tonic C)
```
The tonic is highest, the fifth (G) next, then the third. Note the minor profile peaks at D♯ (= E♭, the minor third).

For each of the 12 tonics × 2 modes, **rotate** the profile and compute the **Pearson correlation** with the song's mean chroma:

$$r = \frac{\sum_i (x_i - \bar x)(p_i - \bar p)}{\sqrt{\sum_i (x_i - \bar x)^2}\ \sqrt{\sum_i (p_i - \bar p)^2}}$$

The highest r wins; r itself is the **key clarity** (≈0.9 for clearly tonal pop, near 0 for atonal or very chromatic music, exactly 0 for a perfectly flat chroma).

## In our code
`estimate_key(chroma_mean)` → `Key(tonic, mode, clarity)`. The key is estimated **once across all windows** of an upload, so every window is rotated consistently. Mode (major=1/minor=0) and clarity are 2 of the 38 harmony numbers; the name ("A minor") goes in `raw`.

## Pitfalls
- **Relative keys** (C major vs A minor) share the same notes; they're the most common confusion. The profiles differ mainly in which note is emphasised as "home".
- The live test said **A♯ major** for "Bohemian Rhapsody". That's B♭ major, written with sharps because our pitch names use sharps only.

## Exercise
Feed `estimate_key` the chroma of a C major scale where every note is equally loud. Does it say C major or A minor? Why is that a hard case?

## Connects to
- [[Chroma]]
- [[Tonnetz]]
- [[Feature Normalisation]]
