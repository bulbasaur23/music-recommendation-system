---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Spectral Features

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_timbre`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
Simple, interpretable statistics of each frame's spectrum. They complement MFCCs: where MFCCs are abstract, these have plain-English meanings ("bright", "noisy", "thin").

## The maths (per frame, S(f) = STFT magnitude)
| Feature | Formula | Meaning |
|---|---|---|
| **Centroid** | $\dfrac{\sum_f f\,S(f)}{\sum_f S(f)}$ | the spectrum's centre of mass = **brightness** |
| **Bandwidth** | $\left(\dfrac{\sum_f S(f)\,(f - \text{centroid})^2}{\sum_f S(f)}\right)^{1/2}$ | spread around the centroid: thin vs full |
| **Rolloff (85%)** | smallest f with $\sum_{f' \le f} S(f') \ge 0.85 \sum S$ | where most energy ends |
| **Contrast** (7 bands) | peak - valley energy within each octave band | clean/tonal (high) vs dense/noisy (low) |
| **Zero-crossing rate** | fraction of adjacent samples changing sign | noisiness / percussiveness |

Centroid is literally a weighted average. A 220 Hz tone (with 2 weaker harmonics) measures ≈360 Hz; white noise ≈5.5 kHz, the middle of the 0–11 kHz band.

## In our code
Mean + std of centroid, bandwidth and rolloff (6), contrast band means (7), ZCR mean + std (2) = the remaining 15 of the 55 timbre numbers. The test `test_noise_is_brighter_and_noisier_than_a_low_tone` checks that noise has >5× the centroid and ZCR of a 220 Hz tone.

## Exercise
Add white noise at increasing levels to a sine. Plot centroid and ZCR against noise level.

## Connects to
- [[Fourier Transform and STFT]]
- [[MFCC]]
- [[Feature Normalisation]]
