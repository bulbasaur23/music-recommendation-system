---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# Mel Scale and Mel Spectrogram

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
Humans hear pitch roughly **logarithmically**: 100→200 Hz sounds as big a jump as 1000→2000 Hz. The **mel scale**, m = 2595·log₁₀(1 + f/700), warps frequency to match. A **mel spectrogram** pools STFT bins into ~128 triangular mel bands and usually takes log(power), approximating loudness perception.

## Why it matters in this project
Mel spectrograms feed MFCCs (timbre) and are what CLAP's audio encoder looks at.

## Connects to
- [[Fourier Transform and STFT]]
- [[MFCC]]
- [[CLAP]]
- [[Transformers and HTSAT]]
