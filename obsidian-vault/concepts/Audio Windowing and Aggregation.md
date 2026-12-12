---
tags: [concept, track/audio]
track: audio
task: 4
status: planned
---
# Audio Windowing and Aggregation

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 4**

## In one paragraph
Catalog songs are 30 s previews; uploads can be any length. To compare fairly, a long upload is cut into **30 s windows** (at most ~4 evenly spaced on CPU), features are computed per window, then **aggregated** (averaged). Within a window, frame-level features become fixed-size vectors via **mean and std over time** (temporal pooling).

## Why it matters in this project
Makes a 4-minute upload comparable with 30 s previews, and keeps CPU time bounded.

## Connects to
- [[Digital Audio Basics]]
- [[MFCC]]
- [[CLAP]]
- [[Feature Normalisation]]
