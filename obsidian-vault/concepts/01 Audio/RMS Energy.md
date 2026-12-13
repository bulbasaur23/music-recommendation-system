---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# RMS Energy

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_dynamics`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
**Dynamics** = how loud the music is and how much its loudness moves. A heavily compressed modern pop master is loud all the time; an orchestral piece whispers then roars. RMS energy per frame is the standard proxy for loudness.

## The maths
Per frame of N samples:

$$\text{RMS} = \sqrt{\frac{1}{N}\sum_{n} x(n)^2}, \qquad \text{dB} = 20 \log_{10}(\max(\text{RMS}, 10^{-5}))$$

The floor $10^{-5}$ (= -100 dB) keeps silence finite: log(0) = -∞ would poison every distance downstream.

**Our 8 dynamics numbers** (over the per-frame dB curve):
| name | meaning |
|---|---|
| `rms_db_mean`, `rms_db_std` | typical loudness, overall variation |
| `rms_db_p10/p50/p90` | quiet parts, median, loud parts |
| `dynamic_range_db` | p95 − p5: compressed pop ≈ 5–8 dB, classical 20–40 dB |
| `loudness_change_std` | std of frame-to-frame dB changes: smooth vs choppy |
| `crest_factor_db` | peak dB − overall RMS dB: punchy transients (high) vs squashed (low) |

Percentiles instead of min/max: one click or one silent frame shouldn't define a song's range.

## In our code
Tests check that ×10 amplitude = +20.0 dB (±0.5) and that a fade-in has >20 dB more range than a steady tone. The [[Digital Audio Basics]] downmix fix matters here: before it, stereo files measured 3 dB louder than mono ones.

## Pitfalls
- Absolute loudness partly reflects **mastering** (the loudness war), not musical character. That's one reason dynamics is a separate group you can switch off in the UI.

## Exercise
Compare `dynamic_range_db` of a recent pop preview and a classical one from iTunes.

## Connects to
- [[Digital Audio Basics]]
- [[Feature Normalisation]]
