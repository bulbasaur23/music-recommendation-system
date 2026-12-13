---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Tempogram

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_tempogram_bands`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
A single tempo number throws away most rhythmic information. Two songs both at 120 BPM can feel completely different: straight four-on-the-floor, swung, or syncopated. A **tempogram** shows, for each moment, how strongly *every* tempo is present: a "rhythm spectrum" over time.

## The maths
Slide a window (≈ 8.9 s, 384 frames) along the onset strength curve $o(t)$. In each window, compute the **autocorrelation**, normalised so lag 0 = 1:

$$T(\tau, t) = \frac{\sum_{s \in \text{win}(t)} o(s)\, o(s + \tau)}{\sum_{s} o(s)^2}$$

Each lag τ corresponds to a tempo $60 \cdot sr / (hop \cdot \tau)$ BPM. So the tempogram is a (lags × frames) matrix.

**Our summary:** average over time → a profile over lags. Then pool into **16 bands evenly spaced on a log-BPM axis from 30 to 300 BPM** (`np.geomspace`). Why log spacing? Tempo, like pitch, is perceived in ratios: 60→120 is the same "distance" as 120→240.

## In our code
16 of the 21 rhythm numbers. Because harmonics of the beat (half, double, triple) appear as peaks in specific bands, this profile captures **metre and feel**, and it's robust to the octave errors that trip up the single tempo value.

## Exercise
Make two click tracks at 120 BPM, one straight and one with every other click delayed by 1/6 beat (a swing). Compare their 16-band profiles.

## Connects to
- [[Tempo and Onsets]]
- [[Feature Normalisation]]
