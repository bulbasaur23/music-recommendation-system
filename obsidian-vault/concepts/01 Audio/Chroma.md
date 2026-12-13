---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Chroma

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_analyse_window`, `_harmony`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
Western music uses 12 pitch classes: C, C♯, D … B. A3, A4 and A5 are all "A". **Chroma** folds the whole spectrum into those 12 bins, ignoring the octave. The result is "how much of each note is sounding", which is exactly what harmony is made of.

## The maths
A **constant-Q transform** (CQT) uses log-spaced bins (36 per octave = 3 per semitone) so each musical note lines up with its own bins. Chroma sums every bin belonging to the same pitch class across all octaves:

$$\text{chroma}(p, t) = \sum_{\text{octave } o} \text{CQT}(12\,o + p,\ t), \qquad p \in \{0..11\}$$

Then each frame is normalised so its loudest pitch class = 1. librosa also estimates **tuning** (how far the recording is from A=440 Hz) so slightly detuned recordings still land in the right bins.

## In our code: key-invariant harmony
Raw chroma of a song in C and the *same* song in D are different vectors: every pitch class shifts by 2. Harmonically, though, they are the same kind of music. So `_harmony` **rotates** chroma by the estimated tonic ([[Key Estimation]]) so index 0 = tonic, index 7 = the fifth, and so on. Then it takes mean + std (24 numbers). The feature names reflect this: `chroma_tonic_mean`, `chroma_P5_mean` (perfect fifth), `chroma_m3_mean` (minor third), etc.

The test `test_harmony_is_key_invariant` proves it: the same I–IV–V–I progression in C and D has **raw** chroma cosine < 0.8 but **rotated harmony** cosine > 0.99.

The unrotated chroma is still kept in `raw["chroma_mean"]` for display and debugging.

## Pitfalls
- A **silent** window has no pitches to estimate tuning from; librosa warns. We silence exactly that message and the rest still works (all-zero chroma).

## Exercise
Compute chroma of an A440 tone: which index peaks? (9.) Then of a C major triad: which three indices light up? (0, 4, 7.)

## Connects to
- [[Fourier Transform and STFT]]
- [[Tonnetz]]
- [[Feature Normalisation]]
- [[Key Estimation]]
