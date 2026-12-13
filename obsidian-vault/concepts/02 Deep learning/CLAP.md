---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: written
---
# CLAP

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 5)** · code: `app/audio/clap.py`, `app/audio/clap_hf.py`
> 📒 Learned in: [[Task 05 - CLAP embeddings and zero-shot genre]]

## What it is
**CLAP** (Contrastive Language-Audio Pretraining, LAION 2023) is the audio counterpart of OpenAI's CLIP: an audio encoder (**HTSAT**) and a text encoder (**RoBERTa**) trained with [[Contrastive Learning]] so that a clip and a description of it land close together in one 512-D space.

We use **`laion/clap-htsat-fused`** (Apache-2.0, the most-used HF CLAP checkpoint, trained on LAION-Audio-630K + AudioSet: general audio that includes a lot of music), pinned to commit `365dea6…`, loaded from **safetensors**.

## The model we didn't use (a lesson in validating pretrained weights)
The design originally named **`laion/larger_clap_music`**. Everything loaded without errors (555/555 tensors, no missing keys), but a sanity check showed it was **effectively untrained**:
- four very different sentences → cosine **0.999** to each other (the text encoder's output barely depends on its input)
- a sine tone, white noise and clicks → audio cosines 0.95–0.99
- every audio·text cosine ≈ 0.018 → flat genre probabilities (1/18 each)
- learned temperature **1.03** (a trained CLAP is 14–100)

Same result under transformers 4.57 and 5.27, so it wasn't our code. The model's own discussion page has an open report of exactly this since Dec 2023 ("Equally-weighted output…"). `clap-htsat-fused` passed the same check: temperature 27.85, tone ↔ "sine wave tone" 0.52, noise ↔ "white noise" 0.40, clicks ↔ "metronome" best match, distinct text vectors (min cosine 0.03).

**Lesson:** "it loads" ≠ "it works". Before building on pretrained weights, run a 30-second semantic sanity check with inputs whose answer you know. `test_text_and_audio_share_one_space` (slow) is that check, permanently.

## Two jobs in this project
1. **`clap` group (512-D):** the song's "overall sound" embedding, capturing production, instrumentation and mood that hand-made features miss.
2. **`genre` group (18-D):** [[Zero-shot Classification]] against text prompts, so uploads without iTunes metadata still get a genre profile.

## How we run it (and why)
| Decision | Why |
|---|---|
| Decode windows again at **48 kHz** | the feature extractor *rejects* other rates |
| Cut each 30 s window into **exact 10 s chunks** | the checkpoint's input is 10 s; longer input uses `truncation="rand_trunc"`, a **random crop** (`np.random.randint` in the source): 2/3 of the audio discarded + a different embedding every run. Exact chunks are deterministic (a test asserts bit-identical repeats). |
| Drop leftovers < 5 s (unless they're everything) | the extractor loop-pads short audio to 10 s, which would over-weight a 2 s tail |
| Batch chunks (8 at a time) | one forward pass for many chunks is far faster than one per chunk |
| Normalise → average → re-normalise | see [[Embeddings]] |
| **`is_longer` forced to False** | fusion models' feature extractor, when no clip in a batch exceeds 10 s, flags a **random** clip as "longer" (a training trick) and sends it through the fusion branch: embeddings would differ run to run. Our chunks are ≤ 10 s, so all-False is correct; 3 repeat runs are bit-identical |
| **Lazy, thread-safe singleton** | ~2–9 s and ~1.0 GB RAM to load (1.1 GB after analysing 12 chunks); loads on first use behind a double-checked lock (a test fires 8 concurrent first requests → 1 load) |
| Torch imported only inside the backend factory | importing the app, unit tests and DB code never pay for torch |
| **Pinned revision** (commit hash; `Settings` rejects anything else) + **safetensors** | a hash means nobody can swap the weights under us, and results are reproducible. safetensors files are raw tensors; a pickle `.bin` can run code when loaded (transformers mitigates with `torch.load(weights_only=True)`) |
| `DISABLE_SAFETENSORS_CONVERSION=1` | found while testing the old model: after loading a `.bin`, transformers starts a background thread that downloads a safetensors copy from the converter bot's **unmerged PR** (`refs/pr/5`) "for next time": +776 MB, and a non-daemon thread that kept our process alive |
| **CPU-only torch** via uv's PyTorch CPU index | PyPI's Linux torch bundles ~3 GB of CUDA; our CI and free HF Space have no GPU. The lockfile has zero NVIDIA packages. |

## Speed (this laptop, CPU)
≈ **0.45 s per 30 s window** (3 chunks) once loaded; 12 chunks (a long upload) ≈ 1.6 s. A whole preview (librosa + CLAP) ≈ 0.9 s.

Real previews, zero-shot top genre: Metallica "Master of Puppets" → **Metal 0.62**; Beethoven "Moonlight Sonata" → **Classical 0.86**.

## Pitfalls
- In **transformers v5**, `get_audio_features` returns an output object, not a tensor. Use `.pooler_output`. Older tutorials break here.
- Changing the model or revision changes the space: every stored `clap` vector becomes incomparable → bump `FEATURE_VERSION`.
- Every load contacts the Hub API, even with a warm cache. In production (Task 11) bake the model into the image and set `HF_HUB_OFFLINE=1`.

## Exercise
Embed the same song's preview and a 10 s excerpt of it, then a different genre. Compare the cosines.

## Connects to
- [[Contrastive Learning]]
- [[Embeddings]]
- [[Transformers and HTSAT]]
- [[Zero-shot Classification]]
- [[Mel Scale and Mel Spectrogram]]
- [[Audio Windowing and Aggregation]]
