---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Audio Windowing and Aggregation

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/windowing.py`, `app/audio/analyze.py`
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
The catalog is made of **30-second previews**; uploads can be any length. Comparing statistics of a 7-minute song with statistics of a 30 s clip is unfair: dynamic range, tempo stability and harmonic variety all grow with length. So we analyse uploads **the way the catalog was analysed**: in 30 s windows, then average.

## The design
`plan_windows(total_seconds)`:
- **≤ 30 s** (all previews): one window, the whole clip.
- **Longer:** take the middle 80% (skip the first and last 10%: intros, outros and fade-outs aren't representative), and place up to **4** windows of 30 s **evenly spaced** in it.
  - 240 s song → offsets 24, 78, 132, 186 s (the last window ends exactly at 216 s = 90%). 600 s → 60, 210, 360, 510 s.
  - 100 s → 10, 60 s. 35 s → one centred window at 2.5 s.
- **Cap of 4:** bounds CPU time on the free HF Space (≈0.4 s per warm window).

**Aggregation:** per-window feature vectors are **averaged** (the mean of window means is the mean over the analysed audio). Key is the exception: it's estimated once from the chroma of *all* windows, so every window is rotated by the same tonic before averaging the harmony vectors.

**Decoding only what we need:** `analyze_file` calls `ffprobe` once (duration + channels), plans the windows, and asks ffmpeg to decode just `[offset, offset+30)` for each (`-ss` before `-i` = fast input seeking). An 8-minute upload never has to be fully decoded.

## Pitfalls
- Averaging hides structure (a song that's half ballad, half metal averages to "medium"). The std features inside each window keep some of this, and CLAP (Task 5) gets the same windows.

## Exercise
What windows does `plan_windows(600, max_windows=4)` produce? Check that they're inside 60–540 s.

## Connects to
- [[Digital Audio Basics]]
- [[MFCC]]
- [[CLAP]]
- [[Feature Normalisation]]
