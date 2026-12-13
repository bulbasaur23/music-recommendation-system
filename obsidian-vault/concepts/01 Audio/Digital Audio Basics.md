---
tags: [concept, track/audio]
track: audio
task: 4
status: written
---
# Digital Audio Basics

> Track 1: Audio & signal processing · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 4)** · code: `app/audio/loading.py`
> 📒 Learned in: [[Task 04 - librosa feature extraction]]

## Intuition
Sound is air pressure wobbling over time. A microphone turns it into a voltage, and an analogue-to-digital converter measures that voltage **sr times per second** (the *sample rate*). Each measurement is a **sample**: a number, conventionally in [-1, 1]. Audio "data" is just a long 1-D array of floats.

30 s at 22,050 Hz = **661,500 floats** (≈ 2.6 MB as float32).

## The maths
**Nyquist-Shannon sampling theorem:** a signal containing no frequencies above *f_max* is perfectly captured if

$$sr > 2 f_{max}$$

The highest frequency a sample rate can represent is the **Nyquist frequency** sr/2. At 22,050 Hz that's 11,025 Hz.

**Aliasing:** a 15 kHz tone sampled at 22,050 Hz doesn't vanish. It *folds back* and masquerades as 22,050 - 15,000 = 7,050 Hz, a false tone. That's why every resampler applies a low-pass (anti-aliasing) filter before downsampling. ffmpeg's resampler does this for us.

**Channels:** stereo = two interleaved arrays, `L R L R ...`. To get mono we reshape to `(n, 2)` and average across the channel axis.

**Decibels:** loudness perception is roughly logarithmic, so we use dB: `20·log10(amplitude)`. ×2 amplitude = +6 dB, ×10 = +20 dB. Full scale (amplitude 1.0) = 0 dBFS; everything real is negative.

## In our code
- `decode()` runs `ffmpeg -ss <offset> -i file -t <dur> -f f32le -ar 22050 -` and reads raw float32 from stdout with `np.frombuffer`. That works for **any format** (AAC previews, mp3, flac, wav), and seeking decodes only the window we need.
- **Why 22,050 Hz:** rhythm, harmony and the timbre envelope live well below 11 kHz. It's half the compute of 44.1 kHz and librosa's standard rate.
- **Why we downmix ourselves:** ffmpeg's `-ac 1` uses a matrix that mixes each channel at -3 dB, so identical L/R came out at 0.707 instead of 0.5 (+3 dB). A mono file and the stereo file of the same audio would then disagree on loudness. Our test `test_mono_and_stereo_versions_of_the_same_audio_decode_identically` locks in the fix: decode with the file's own channel count (from `ffprobe`) and `mean(axis=1)`.

## Pitfalls
- `np.frombuffer` returns a **read-only view** of the bytes. Some libraries write in place, and `.mean()` conveniently returns a fresh array.
- Interleaved data whose length isn't a multiple of the channel count gets truncated to whole frames.

## Exercise
Generate a 15 kHz sine at 44.1 kHz, then naively take every 2nd sample (no filter) to fake 22.05 kHz. Plot the spectrum: where does the peak appear? (Answer: 7,050 Hz.)

## Connects to
- [[Fourier Transform and STFT]]
- [[Audio Windowing and Aggregation]]
- [[How the system works]]
- [[RMS Energy]]
