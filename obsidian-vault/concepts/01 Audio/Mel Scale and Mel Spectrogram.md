---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Mel Scale and Mel Spectrogram

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_analyse_window`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
We hear pitch **logarithmically**: 100→200 Hz sounds like the same step as 1,000→2,000 Hz (one octave each). A linear spectrogram spends most of its 1,025 bins on high frequencies where our ears are coarse. The **mel scale** warps frequency to match perception, and a **mel spectrogram** pools the linear bins into perceptually even bands.

## The maths
$$m = 2595 \cdot \log_{10}\!\left(1 + \frac{f}{700}\right)$$

Roughly linear below ~700 Hz, logarithmic above. A **mel filterbank** is a set of overlapping triangular filters, evenly spaced in mel (so narrow at low Hz, wide at high Hz). Each band's value is a weighted sum of STFT power:

$$M(b, t) = \sum_k F_b(k)\, |S(k, t)|^2$$

Then **log power** (dB), because loudness perception is also logarithmic:

$$\text{log-mel} = 10 \log_{10}(\max(M, \text{amin}))$$

with `top_db = 80` clipping everything more than 80 dB below the peak. That prevents silence from dominating as -∞.

## In our code
`mel = melspectrogram(S=magnitude**2, n_mels=128)` → `power_to_db(..., top_db=80)`. 128 bands is the common choice for music. This log-mel matrix feeds both [[MFCC]] and the onset detector ([[Tempo and Onsets]]). CLAP (Task 5) also consumes log-mel spectrograms, which is why mel is the bridge between classic features and deep learning.

## Pitfalls
- `power_to_db` expects **power** (magnitude²), `amplitude_to_db` expects magnitude. Mixing them up halves or doubles every dB value.

## Exercise
Compute the mel value of 500, 1,000, 2,000 and 4,000 Hz. Notice that the gaps shrink as frequency doubles.

## Connects to
- [[Fourier Transform and STFT]]
- [[MFCC]]
- [[CLAP]]
- [[Transformers and HTSAT]]
- [[Tempo and Onsets]]
