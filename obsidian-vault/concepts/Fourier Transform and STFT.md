---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# Fourier Transform and STFT

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
The **Fourier transform** rewrites a signal as a sum of sine waves: *which frequencies, how strong*. Music changes over time, so the **Short-Time Fourier Transform** slides a short window (e.g. 2048 samples ≈ 93 ms) along the signal with a hop (e.g. 512) and takes an FFT per window, giving a **spectrogram** (time × frequency × magnitude). Window size trades time precision against frequency precision (the uncertainty principle).

## Why it matters in this project
The spectrogram is the input to almost every librosa feature we compute.

## Connects to
- [[Digital Audio Basics]]
- [[Mel Scale and Mel Spectrogram]]
- [[Spectral Features]]
- [[Chroma]]
- [[Tempo and Onsets]]
