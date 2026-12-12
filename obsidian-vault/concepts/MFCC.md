---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# MFCC

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
**Mel-frequency cepstral coefficients**: take the log-mel spectrum of each frame, then a **DCT** (discrete cosine transform) to decorrelate it, and keep the first ~20 coefficients. They describe the **spectral envelope**, the overall shape that makes a violin sound unlike a trumpet playing the same note. That's timbre, largely independent of pitch.

## Why it matters in this project
Core of the **timbre** feature group: mean and std of 20 MFCCs over time.

## Connects to
- [[Mel Scale and Mel Spectrogram]]
- [[Spectral Features]]
- [[Feature Normalisation]]
- [[Late Fusion of Feature Groups]]
