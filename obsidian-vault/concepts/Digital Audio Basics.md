---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# Digital Audio Basics

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
Sound is air-pressure variation over time. A computer stores it as **samples**: amplitude measured *sr* times per second (sample rate, e.g. 22,050 Hz). The **Nyquist theorem** says sr must be > 2× the highest frequency you want to keep, or high frequencies fold back as false low ones (**aliasing**). Stereo is two channels; we average to **mono**.

## Why it matters in this project
Every feature starts here: we decode previews/uploads to mono at 22.05 kHz (librosa) and 48 kHz (CLAP).

## Connects to
- [[Fourier Transform and STFT]]
- [[Audio Windowing and Aggregation]]
- [[How the system works]]
