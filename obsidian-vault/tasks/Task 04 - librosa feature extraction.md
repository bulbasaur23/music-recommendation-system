---
tags: [task]
task: 4
status: done
date: 2026-12-12
commits: [09d7e93]
tests: 94 passed + 1 live
---
# Task 04 · librosa feature extraction

> [[Task Log]] · ← [[Task 03 - iTunes client]] · next → [[Task 05 - CLAP embeddings and zero-shot genre]]

## Goal
Turn any audio, whether a 30 s preview or a 7-minute upload, into the **same 122 named numbers** in four groups. The fixed size is what makes kNN possible.

## What was built
```
file ─ffprobe─► duration, channels ─plan_windows─► ≤4 × 30 s windows
     ─ffmpeg -ss/-t f32le─► mono float32 @ 22,050 Hz (channel mean in numpy)
     ─per window: STFT → frame features → mean/std pooling─► average over windows
     ─► timbre 55 · rhythm 21 · harmony 38 · dynamics 8  + raw {tempo, key, …}
```
| File | Role |
|---|---|
| `app/audio/loading.py` | `probe` / `decode` through ffmpeg subprocesses |
| `app/audio/windowing.py` | `plan_windows`: ≤ 30 s → whole clip; longer → up to 4 windows spaced across the middle 80% |
| `app/audio/features.py` | `extract_features`, `FEATURE_NAMES`, `FEATURE_DIMS`, `FEATURE_VERSION = 1` |
| `app/audio/keys.py` | Krumhansl–Schmuckler key estimation |
| `app/audio/analyze.py` | `analyze_file`: file → windows → decode → features |
| `tests/audio_signals.py` | synthetic tones, chords, click tracks and noise with known answers |

## Concepts
- [[Digital Audio Basics]]: sampling, Nyquist (22,050 Hz keeps everything ≤ 11,025 Hz), aliasing.
- [[Fourier Transform and STFT]]: n_fft 2048 (~93 ms, 10.8 Hz bins), hop 512 (~23 ms); the time–frequency trade-off.
- [[Mel Scale and Mel Spectrogram]]: `m = 2595·log₁₀(1 + f/700)`, 128 bands, log power.
- [[MFCC]]: a DCT of the log-mel spectrum; 20 coefficients ≈ the spectral envelope = timbre.
- [[Spectral Features]]: centroid (brightness), bandwidth, rolloff, contrast, ZCR.
- [[Tempo and Onsets]]: spectral flux, BPM, octave errors.
- [[Tempogram]]: a rhythm "spectrum", 16 log-spaced bands from 30 to 300 BPM.
- [[Chroma]]: 12 pitch classes from the CQT.
- [[Key Estimation]]: correlate against 24 rotated major/minor profiles.
- [[Tonnetz]]: 6-D harmonic-relationship space.
- [[RMS Energy]]: loudness in dB, dynamic range (p95 − p5), crest factor.
- [[Audio Windowing and Aggregation]]: windows, temporal pooling, averaging.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Decode with an **ffmpeg subprocess** (`-ss` seek, `f32le` to stdout) | `librosa.load` | libsndfile can't read AAC (iTunes previews); audioread is deprecated; seeking decodes only the windows needed |
| Downmix = numpy channel mean at the native channel count | ffmpeg `-ac 1` | `-ac 1` adds +3 dB (error #1) |
| 22,050 Hz, n_fft 2048, hop 512, 128 mels, 20 MFCC | 44.1 kHz | the features live below 11 kHz; half the compute; the MIR standard |
| ≤ 4 × 30 s windows in the middle 80%, averaged | the whole song | fair against 30 s previews; bounded CPU; intros and outros aren't representative |
| **Key-invariant harmony:** rotate chroma to the estimated tonic | raw chroma | the same progression in C and D should match (cosine > 0.99 rotated vs < 0.8 raw); the key name is kept in `raw` |
| Raw (un-normalised) features; z-scoring in Task 8 | normalise here | z-scores need catalog statistics; the extractor stays a pure function |
| NaN/inf guard, −100 dB floors, `AudioTooShortError` < 3 s, `AudioDecodeError` | let numpy produce NaN | one NaN poisons every kNN distance; errors map to clean 400s later |
| Every dimension named (`timbre.mfcc_03_mean`, …) | anonymous vectors | explainable similarity; easier bug-spotting |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Test expected a peak of 0.5, got **0.707**; stereo files came out **+3 dB** louder than mono | ffmpeg's `-ac 1` mixes each channel at −3 dB, a constant-power pan law | decode at the native channel count, average in numpy; test: mono == stereo | defaults of mature tools embed assumptions; a known-answer test catches them |
| 2 | Bohemian Rhapsody (a ~72 BPM ballad) → **143.6 BPM** | a tempo **octave error**: the pulse exists at several levels | not a bug; tempo is 1 of 21 rhythm numbers and the tempogram bands describe the full profile | design features robust to known failure modes |
| 3 | First analysis ≈ 32 s, later ≈ 3.5 s per process, then 0.35 s per window | numba JIT-compiles librosa's maths, then caches it | documented; Task 9 must warm up at startup | cold-start cost is real latency for the first user |
| 4 | Warning spam on silent audio: "Trying to estimate tuning from empty frequency set" | `chroma_cqt` estimates tuning even when there's no pitch content | filter **that exact message** inside `warnings.catch_warnings()` | silence only the warning you understand, never all warnings |
| 5 | My pre-task explanation said windows at 24/66/108/150 s | an arithmetic slip in the explanation; the code was right | corrected: **24, 78, 132, 186 s** (the last ends at 216 s = 90%) | check explanations against the code's output |
| 6 | The Spectral Features note cited the wrong centroid for a test tone | the note was written before measuring | corrected to the measured ≈ 360 Hz (a 220 Hz tone + harmonics) | write numbers into notes *after* measuring them |

## Verification
- 94 tests pass; ruff clean. Known answers: clicks at 90/120/140 BPM within ±4%; 440 Hz → A; I–IV–V–I → C major; minor progression → A minor; noise brighter than a tone; fade-in → wider range; ×10 amplitude → +20 dB; silence → finite; garbage → `AudioDecodeError`.
- Live preview: Bohemian Rhapsody → A♯ major (= B♭), 143.6 BPM; 0 temp files left.
- CI installs ffmpeg via apt.

## Connects to
- [[Task Log]]
- [[Digital Audio Basics]]
- [[Fourier Transform and STFT]]
- [[Mel Scale and Mel Spectrogram]]
- [[MFCC]]
- [[Spectral Features]]
- [[Tempo and Onsets]]
- [[Tempogram]]
- [[Chroma]]
- [[Key Estimation]]
- [[Tonnetz]]
- [[RMS Energy]]
- [[Audio Windowing and Aggregation]]
