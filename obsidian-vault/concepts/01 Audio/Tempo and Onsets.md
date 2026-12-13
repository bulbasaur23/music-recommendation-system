---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Tempo and Onsets

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_rhythm`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
Rhythm starts with **onsets**: moments when something new begins (a drum hit, a plucked string). If onsets recur regularly, there's a **beat**, and its rate is the **tempo** in beats per minute.

## The maths
**Onset strength (spectral flux):** for each frame, sum the *increases* in log-mel energy across bands compared with the previous frame:

$$o(t) = \sum_b \max\big(0,\ \text{logmel}(b, t) - \text{logmel}(b, t-1)\big)$$

Only increases count (half-wave rectification): a note ending isn't an onset. Peaks in $o(t)$ = onsets.

**Tempo:** autocorrelate the onset curve. A periodic pulse correlates strongly with itself shifted by one beat period:

$$R(\tau) = \sum_t o(t)\, o(t + \tau)$$

Convert the best lag τ (frames) to BPM: $60 \cdot sr / (hop \cdot \tau)$. librosa weights candidates with a log-normal **prior** centred near 120 BPM, because humans most often tap there.

**Beat tracking** (Ellis 2007): dynamic programming that chooses beat times which (a) land on strong onsets and (b) are spaced close to the tempo period.

## In our code
5 rhythm numbers: tempo, onset strength mean/std, **onset rate** (onsets per second: busy vs sparse), and **beat-interval CV** = std/mean of the gaps between beats (≈0 for a drum machine, high for rubato). Plus the 16 [[Tempogram]] bands.

## Pitfalls we saw
- **Octave errors:** the live test analysed Queen's "Bohemian Rhapsody" preview as **143.6 BPM**; the ballad pulses at ≈72. The pulse genuinely exists at several levels (half, double), and the estimator picked double. That's why tempo is only 1 of 21 rhythm numbers and the tempogram profile carries the rest.
- **Frame quantisation:** 120 BPM measures as 117.5 because the lag must be a whole number of 23 ms frames.

## Exercise
Run `librosa.feature.tempo` on a click track at 60 BPM. Does it return 60 or 120? Why might the prior matter?

## Connects to
- [[Fourier Transform and STFT]]
- [[Tempogram]]
- [[Feature Normalisation]]
- [[Mel Scale and Mel Spectrogram]]
