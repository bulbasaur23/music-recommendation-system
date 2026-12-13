---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# MFCC

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_timbre`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
A violin and a trumpet playing the same A440 have the same **pitch** but different **timbre**, because energy is spread differently across their harmonics. That overall shape of the spectrum is the **spectral envelope**. MFCCs compress the envelope into ~20 numbers that are roughly independent of which note is being played. They powered speech recognition for 40 years.

## The maths
Per frame:
1. log-mel spectrum, 128 values (see [[Mel Scale and Mel Spectrogram]])
2. **discrete cosine transform (DCT-II)**:

$$c_n = \sum_{b=0}^{B-1} \text{logmel}_b \cdot \cos\!\left[\frac{\pi n}{B}\left(b + \tfrac{1}{2}\right)\right]$$

3. keep $c_1 .. c_{20}$

Why a DCT? Neighbouring mel bands are strongly correlated (a bright sound is bright across many bands). The DCT re-expresses the spectrum as a sum of cosine *shapes*: $c_1$ ≈ the overall level, $c_2$ ≈ the tilt (bright vs dark), higher ones ≈ finer curvature. Truncating at 20 keeps the **smooth envelope** (timbre) and discards the fine ripples (individual harmonics, which depend on pitch). The output coefficients are also nearly **decorrelated**, which makes distances between them more meaningful.

The name: the "cepstrum" is a spectrum of a log-spectrum (spec→ceps, a pun from 1963).

## In our code
`mfcc(S=log_mel, n_mfcc=20)` → **mean and std over time** of each coefficient = 40 of the 55 timbre numbers. The mean says "what this song usually sounds like", the std says "how much its colour changes" (a solo piano vs a song alternating between a quiet verse and a distorted chorus).

## Pitfalls
- $c_1$ mostly tracks loudness and has a huge range (≈ -500 for quiet audio). Without z-scoring ([[Feature Normalisation]], Task 8) it would dominate every distance. That's why normalisation is mandatory before cosine similarity.

## Exercise
Compute MFCCs of the same note played on two instruments (or a sine vs a square wave) and compare $c_2..c_5$.

## Connects to
- [[Mel Scale and Mel Spectrogram]]
- [[Spectral Features]]
- [[Feature Normalisation]]
- [[Late Fusion of Feature Groups]]
