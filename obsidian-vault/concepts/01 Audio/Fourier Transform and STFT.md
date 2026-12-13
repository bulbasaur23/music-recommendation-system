---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Fourier Transform and STFT

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/features.py` (`_analyse_window`)
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
A waveform tells you **when** things happen but not **which pitches** are present. The Fourier transform answers the second question: it rewrites any signal as a sum of sine waves and tells you how strong each frequency is. Music changes over time, though, so we take many short Fourier transforms on overlapping slices. That's the **Short-Time Fourier Transform**, and its magnitude is the **spectrogram** (frequency × time picture).

## The maths
**Discrete Fourier transform** of N samples:

$$X(k) = \sum_{n=0}^{N-1} x(n)\, e^{-2\pi i\, kn/N}, \quad k = 0..N-1$$

Each X(k) is a complex number: |X(k)| is the strength of frequency $f_k = k \cdot sr / N$, and its angle is the phase (we discard phase). The **FFT** computes this in O(N log N) instead of O(N²).

**STFT:** slide a window of N samples along the signal, `hop` samples at a time, multiplying each slice by a smooth **window function** w(n) (Hann) so its edges fade to zero:

$$S(k, m) = \sum_{n} x(n + m\cdot hop)\, w(n)\, e^{-2\pi i\, kn/N}$$

Without the window, the abrupt cut at slice edges acts like a click and smears energy into every frequency (**spectral leakage**).

**Our numbers (n_fft = 2048, hop = 512, sr = 22,050):**
| quantity | value |
|---|---|
| frame length | 2048 / 22050 ≈ **93 ms** |
| frequency resolution | 22050 / 2048 ≈ **10.8 Hz per bin** |
| bins | n_fft/2 + 1 = **1025** (real signals are symmetric) |
| hop | 512 / 22050 ≈ **23 ms** (≈ 43 frames/s) |
| 30 s window | ≈ **1,292 frames** |

**The time-frequency trade-off (uncertainty principle):** Δt · Δf ≥ constant. Long frames resolve close pitches (good for harmony) but blur drum hits. Short frames time onsets sharply but smear pitch. 2048/512 is the standard compromise for music.

## In our code
`_analyse_window` computes **one** STFT magnitude and reuses it for the mel spectrogram, centroid, bandwidth, rolloff and contrast. That avoids computing the same FFTs five times. Chroma uses a separate **constant-Q transform** (log-spaced bins, one per third of a semitone), because notes are log-spaced.

## Pitfalls
- The 43 frames/s frame rate quantises tempo: a 120 BPM click track measures **117.5**, the nearest value the frame grid can express. Our tests allow ±4%.

## Exercise
`librosa.stft` a 440 Hz sine with n_fft=2048. Which bin peaks? (440 / 10.77 ≈ bin 41.) Repeat with n_fft=256 and see the peak smear across bins.

## Connects to
- [[Digital Audio Basics]]
- [[Mel Scale and Mel Spectrogram]]
- [[Spectral Features]]
- [[Chroma]]
- [[Tempo and Onsets]]
