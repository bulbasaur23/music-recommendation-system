---
tags: [task]
task: 5
status: done
date: 2026-12-13
commits: [425848b]
tests: 115 passed + 9 slow
---
# Task 05 · CLAP embeddings and zero-shot genre

> [[Task Log]] · ← [[Task 04 - librosa feature extraction]] · next → [[Task 06 - Ingestion pipeline]]

## Goal
Add **learned** features next to the hand-designed ones:
- `clap`: a 512-D "overall sound" embedding.
- `genre`: 18 zero-shot probabilities from text prompts, with no labelled training data, so uploads without metadata get a genre too.

## What was built
| File | Role |
|---|---|
| `app/audio/clap.py` | `ClapEmbedder`: exact 10 s chunks → embed in one batch → normalise → mean → re-normalise; zero-shot softmax with the learned temperature; lazy, thread-safe model load (double-checked lock); a `ClapBackend` protocol so tests use a fake |
| `app/audio/clap_hf.py` | the only file importing torch/transformers: `HFClapBackend` (safetensors, pinned revision, `inference_mode`) |
| `app/audio/genre_prompts.py` | 18 genres × 3 phrasings; import fails if they drift from the iTunes seed genres |
| `app/audio/analyze.py` | `analyze_file(path, embedder=)` now returns all **six** DB groups (`GROUP_DIMS`) |
| `backend/.python-version` | Python **3.11** pinned |

## Concepts
- [[Embeddings]]: meaning as geometry; with L2-normalised vectors, cosine = dot product.
- [[Contrastive Learning]]: InfoNCE over an N×N similarity matrix; the learned temperature (logit scale).
- [[Transformers and HTSAT]]: self-attention `softmax(QKᵀ/√d)V`, Swin windows, patch merging; the RoBERTa text tower.
- [[CLAP]]: shared audio–text space; this project's model story.
- [[Zero-shot Classification]]: a classifier made of sentences; prompt ensembling.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| **`laion/clap-htsat-fused`** (user's choice) | `laion/larger_clap_music` (planned) · `larger_clap_general` | the music checkpoint is broken (error #1); the fused model passed the sanity test (temperature 27.85; tone, noise and clicks each match their own text) |
| Pin the revision to a 40-hex **commit hash**, load **safetensors**; `Settings` rejects non-hash revisions | `revision="main"` | weights can't change under us; safetensors can't execute code on load (pickle `.bin` can) |
| Exact 10 s chunks at 48 kHz; a tail < 5 s is dropped unless it's all there is | pass 30 s directly | the model input is 10 s, and longer input is **randomly cropped** (`rand_trunc`): non-deterministic and 2/3 of the audio wasted |
| Song embedding = normalise each chunk → mean → re-normalise | mean of raw outputs | a centre of mass on the unit sphere; cosine stays a dot product |
| Zero-shot over the **18 seed genres**, 3 prompts each, averaged | 1 prompt per genre; a trained classifier | prompt ensembling reduces wording sensitivity; the same labels as iTunes make it measurable in Task 12 |
| `genre` group = all 18 probabilities; top-3 in `raw` | store only the argmax | "70% rock / 20% metal" songs sit close together |
| `ClapBackend` protocol + lazy singleton; torch imported only in the factory | load at import | fast imports and tests; one load per process; fake backend in unit tests |
| CPU-only torch from the PyTorch CPU index (`[tool.uv.sources]`) | PyPI torch | PyPI's Linux wheel bundles ~3 GB of CUDA; no GPU in CI or on HF; the lock has 0 NVIDIA packages |
| Pin **Python 3.11** (user's choice) | stay on 3.14 | CI and the design use 3.11; under 3.11 the lock resolves librosa 0.11 and all tests pass |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | `larger_clap_music` loaded with no errors, but: any two texts had cosine **0.999**, audio·text ≈ **0.018** for everything, temperature **1.03** | the Hub checkpoint is **effectively untrained**; identical under transformers 4.57.6 and 5.27.1; an open report on the model page since Dec 2023 | the user switched to `clap-htsat-fused`; `test_text_and_audio_share_one_space` is now a permanent slow test | **"it loads" ≠ "it works"**: sanity-check pretrained weights with known answers |
| 2 | Same audio → different embeddings between runs | the fusion feature extractor flags a **random** clip as `is_longer` when no clip in the batch is longer than 10 s (a training trick) | force `is_longer` all-False (accurate: our chunks are exactly 10 s) | read the preprocessing source; determinism is a feature you must protect |
| 3 | The smoke script never exited; an extra 776 MB download appeared | after loading a `.bin`, transformers starts a **non-daemon thread** that downloads a converter bot's unmerged `refs/pr/5` safetensors copy | `DISABLE_SAFETENSORS_CONVERSION=1`; killed my stuck processes with `taskkill //PID` (MSYS PIDs didn't work); deleted the partial download | libraries do background work you didn't ask for; watch the network and the threads |
| 4 | Tests ran on Python **3.14.7** without anyone noticing | uv picked the newest interpreter because only `requires-python >= 3.11` was set | `backend/.python-version` = 3.11; venv recreated | pin the interpreter like any other dependency |
| 5 | `top_genres()` returned wrong labels with custom prompts | it used the global `GENRE_LABELS` instead of the result's own labels (a unit test caught it) | `ClapResult` carries its own `genre_labels` | results should carry their own context |
| 6 | ruff E501 in the live test | a long f-string | split it | let the linter run before committing |
| 7 | A Windows memory API returned 0 for process RSS | that API is unreliable here | measured with `tasklist` instead: ~1.02 GB after load | cross-check a measurement that looks impossible |
| 8 | First model download took **434 s** (614 MB) | network at ~0.4–2 MB/s | resumable cache; noted for Task 7 (cache it in CI) and Task 11 (bake it into the image, `HF_HUB_OFFLINE=1`) | plan for model weights like any other large artifact |

## Verification
- 115 tests pass; 9 slow tests pass on Python 3.11.9; ruff clean.
- Measured: load 2–9 s, ~1.0 GB RAM; a 30 s window ≈ 0.45 s; a full preview ≈ 0.9 s; bit-identical across 3 runs.
- Real previews: Metallica → **Metal 0.62** (Blues 0.13, Rock 0.10); Moonlight Sonata → **Classical 0.86**.

## Interlude after this task: dependency audit
Asked to "uninstall unnecessary dependencies":
- **Finding:** all 16 declared packages are used. `httpx2` is the TestClient backend; `psycopg` is loaded by SQLAlchemy via the URL, never imported directly.
- **Cleaned outside the repo:** `uv cache prune` freed 755 MB (2.9 → 2.2 GB); 48 stale `cpython-314` `.pyc` files deleted. Tests still pass.
- **Small errors on the way:**
  - `du` over the uv cache ran past the 300 s timeout, so I used `uv cache size`.
  - `find -prune … -delete` is invalid, because `-delete` implies `-depth`; I used `-not -path` instead.
- **Left alone:** Python 3.13/3.14 and other projects' Hugging Face caches, since they aren't clearly ours.

## Connects to
- [[Task Log]]
- [[Embeddings]]
- [[Contrastive Learning]]
- [[Transformers and HTSAT]]
- [[CLAP]]
- [[Zero-shot Classification]]
