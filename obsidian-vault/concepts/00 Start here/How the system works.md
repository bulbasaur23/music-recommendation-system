---
tags: [concept, track/foundations]
track: foundations
task: 0
status: written
---
# How the system works

> Back to [[MENTOR]] · [[Concept Map]] · [[PROJECT_IDEA]]
> 📒 Learned in: [[Task 00 - Docs and repo bootstrap]]

## The core idea: "similar" = "close in a vector space"
A song is a long list of air-pressure samples, e.g. 30 s × 22,050 samples/s = **661,500 numbers**. Two recordings of the *same* song can have completely different samples, so comparing raw samples is useless.

So we **describe** each song with a small set of meaningful numbers:
- *How bright is it?* (spectral centroid)
- *How fast?* (tempo)
- *Which notes dominate?* (chroma)
- … plus a learned 512-number "vibe" vector from a neural network ([[CLAP]]).

Each song becomes a **point in space**. Similar-sounding songs end up close together. Recommendation = "find the nearest points" = **[[kNN]]**.

```
audio (661,500 samples) ──► feature extraction ──► ~700 numbers ──► nearest neighbours
```

## Why groups?
We keep features in separate **groups** (timbre, rhythm, harmony, dynamics, genre, clap) instead of one big vector. The filter toggles then simply decide which groups count:

```
score(A, B) = average over enabled groups g of cosine(A_g, B_g)
```
Turn off *rhythm*, and two songs with different tempos but the same instruments now rank close. See [[Late Fusion of Feature Groups]].

## The two data paths
```
WRITE PATH (building the catalog)
 GitHub Actions cron ─► iTunes RSS/search ─► download 30s preview (temp file)
   ─► librosa features + CLAP embedding ─► store vectors in Postgres ─► DELETE audio

READ PATH (a user query)
 search "song name" ─► in catalog? ─yes─► its vectors
                         └─no─► iTunes? ─yes─► ingest now (same as write path) ─► its vectors
                                     └─no─► "Error"
 upload file ─► 30 s windows ─► features per window ─► average ─► vectors ─► delete file
 vectors + enabled filters ─► kNN over catalog ─► top-k songs (+ per-group similarity)
```

## Why we never keep audio
Apple lets apps play previews from Apple's own URLs, but re-hosting or streaming them from our server isn't allowed. Numbers derived from the audio (features) can't be turned back into the song, so we keep only those.

## Exercise
Before Task 4: pick two songs you know well. Write down how *you* would say they're similar or different in timbre, rhythm, harmony and dynamics. Later, compare your intuition with what the features say.

## Connects to
- [[Digital Audio Basics]]
- [[MFCC]]
- [[Chroma]]
- [[Tempo and Onsets]]
- [[RMS Energy]]
- [[CLAP]]
- [[kNN]]
- [[Late Fusion of Feature Groups]]
- [[Background Jobs and Schedulers]]
- [[Safe Downloads and SSRF]]
