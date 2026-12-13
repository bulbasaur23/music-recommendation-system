---
tags: [hub]
---
# Project Idea: Music Recommendation System

> Related: [[Home]] · [[STATUS]] · [[Task Log]] · [[MENTOR]] · [[Concept Map]] · [[ENGINEERING_GUIDE]] · [[specs/2026-12-10-music-recsys-design|Design spec]]

## One-liner
Upload a song (any length) or search for one by name, and get songs that **sound** similar: similar timbre, rhythm, harmony, dynamics, genre and overall vibe. On/off filters choose which of those characteristics count.

## Why
A learning + portfolio project: real audio ML (librosa features + CLAP embeddings + kNN), a real backend and database, and a live free demo.

## How it works (big picture)
1. **Catalog building.** A scheduled worker (GitHub Actions cron) fetches 30-second iTunes previews, turns each into numbers (features + embeddings), stores the numbers and **deletes the audio**. We never store or stream music.
2. **Search.** The user types a song name. If it's in our catalog, we use it. If not, we look it up on iTunes, analyse it on the fly and add it. If iTunes doesn't have it either, we show **"Error"**.
3. **Upload.** The user uploads an audio file of any length. We analyse it in 30-second windows, average the results, then delete the file.
4. **Recommend.** kNN over the feature vectors, using only the characteristic groups the user has switched on.

See [[How the system works]] for the full pipeline with diagrams.

## Characteristics (filters, v1 = on/off)
| Filter | What it captures | How |
|---|---|---|
| Timbre | tone colour: "what instruments / production does it sound like" | [[MFCC]], spectral features (librosa) |
| Rhythm | tempo, groove, beat strength | [[Tempo and Onsets]], [[Tempogram]] (librosa) |
| Harmony | key, chords, tonal colour | [[Chroma]], [[Tonnetz]] (librosa) |
| Dynamics | loudness and how it changes | [[RMS Energy]] (librosa) |
| Genre | style category | [[CLAP]] zero-shot classification |
| Overall sound | holistic "vibe" | [[CLAP]] audio embedding |

## Scope
- **In (v1):** search, upload, on/off filters, scheduled crawl, on-demand ingest, free live deployment.
- **Out (v1):** accounts, weighted sliders, playlists, mobile app.
- **Anti-goals:** storing or serving audio; a black box we can't explain; notebook-quality code.

## Stack
FastAPI · React+Vite+TS · PostgreSQL + pgvector (Supabase) · librosa · CLAP (HF transformers) · numpy kNN · Hugging Face Spaces · GitHub Actions
