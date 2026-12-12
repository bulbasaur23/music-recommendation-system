---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# Chroma

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
A **chromagram** folds all frequencies into the **12 pitch classes** (C, C♯, …, B), ignoring the octave: 'how much of each note is sounding'. It's computed from a constant-Q transform (log-spaced bins matching musical semitones). Averaging over time hints at the **key**; patterns over time reflect chords.

## Why it matters in this project
Core of the **harmony** group (chroma mean/std + estimated key/mode). Tested: a 440 Hz sine peaks at pitch class A.

## Connects to
- [[Fourier Transform and STFT]]
- [[Tonnetz]]
- [[Feature Normalisation]]
