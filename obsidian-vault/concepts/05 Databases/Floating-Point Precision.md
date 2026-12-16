---
tags: [concept, track/database]
track: database
task: 8c
status: written
---
# Floating-Point Precision

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8c (`track_features.clap` as `halfvec`, `scripts/precision_check.py`)
> 📒 Learned in: [[Task 08c - Half-precision CLAP storage]]

## Intuition
A float is a number written in scientific notation with a fixed number of digits: `1.2345 × 10⁻³`. The **mantissa** holds the digits, the **exponent** says where the point goes. Fewer bits for the mantissa means fewer significant digits; fewer bits for the exponent means a smaller range of sizes. It's like a ruler whose marks are dense near zero and spread out far from it: the *relative* error stays about the same everywhere, but the *absolute* gap between neighbouring values grows with the number's size.

## The maths / mechanism
IEEE 754 stores `value = (−1)^sign × 1.mantissa × 2^(exponent − bias)`.

| Type | Bits (sign / exponent / mantissa) | Relative precision (unit roundoff `u = 2^−(m+1)`) | Largest | Smallest normal |
|---|---|---|---|---|
| float32 (`vector`) | 1 / 8 / 23 | 2⁻²⁴ ≈ 6.0 × 10⁻⁸ (~7 digits) | 3.4 × 10³⁸ | 1.2 × 10⁻³⁸ |
| float16 (`halfvec`) | 1 / 5 / 10 | 2⁻¹¹ ≈ 4.9 × 10⁻⁴ (~3 digits) | 65,504 | 6.1 × 10⁻⁵ |

- **Rounding error:** a stored value `x̂ = x(1 + δ)` with `|δ| ≤ u`. For float16, every number is within 0.049% of the original.
- **Spacing grows with size:** between `2^e` and `2^(e+1)` there are `2^m` evenly spaced values, so the gap is `2^(e−m)`. For float16 between 4,096 and 8,192 the gap is `2^(12−10)` = **4**: 7,924 can only be stored as 7,924 or 7,928.
- **Below the smallest normal** (subnormals), float16 keeps fewer and fewer significant bits until values under ~6 × 10⁻⁸ become 0.
- **Worked example (our test):** 0.123456789 → float32 0.12345679 (8 digits right) → float16 **0.12347412** (3–4 digits right; error 1.7 × 10⁻⁵, i.e. 1.4 × 10⁻⁴ relative, inside `u`).

**Why cosine similarity barely notices.** CLAP vectors are compared by cosine `a·b / (|a||b|)`. If every component gets a relative error ≤ `u`, the dot product and both norms each move by at most ~`u` relative, so the cosine moves by a few × `u` ≈ 10⁻³ in the worst case; random rounding errors mostly cancel, so in practice it's smaller. Measured on 342 songs: largest score change **0.0015**, top-10 identical on average (10.000/10), same order in 99.8% of searches. Rankings only flip when two candidates' scores differ by less than that, and such near-ties are just as fragile to adding or removing one song (one song removed: same order only 86.2% of the time).

## In this project
- `track_features.clap` is `halfvec` (Task 8c): 512 × 2 bytes = 1,024 bytes + an 8-byte header, instead of 2,052. That saves ~1 KB of a song's ~6 KB.
- The other five groups stay `vector` (float32). They hold raw values with very different scales: timbre reaches 7,924 (float16 gap 4 there) and has values as small as 5.6 × 10⁻⁶ (subnormal in float16); genre probabilities go down to 4.4 × 10⁻⁷. CLAP vectors are L2-normalised, so every component sits in a comfortable range (|max| 0.19).
- Precision is a **storage** choice only: `load_catalog` still builds float32 numpy matrices (numpy's float16 matmul is slow and gains nothing in RAM terms at our size).
- `scripts/precision_check.py` measures the effect before (`simulate`) and after (`snapshot` / `compare`) any precision change.

## Pitfalls
- **Range, not just digits:** float16 overflows above 65,504 (to infinity) and loses everything below ~6 × 10⁻⁸. Check `|max|` and the smallest non-zero `|value|` per column before converting.
- **Recompute anything derived from the stored values:** our z-score stats are computed from the stored vectors, so they were recomputed after the switch. The automatic staleness check can't see a precision change (same song count, no new rows).
- **Exact equality in tests:** a test that writes a value and expects it back to 1e-6 breaks for `halfvec`. Postgres rounds to float16 exactly as numpy's `astype(np.float16)` does, so tests compare against that rounding.
- **Lossless compression doesn't help much:** the mantissa bytes of float32 embeddings look random (≈ 8 bits of entropy per byte), so zlib/lzma saved only 4–7%. Fewer bits is the only real lever.

## Exercise
A timbre value of 3,000.7 is stored as float16. Which values can it become, and what is the relative error? (Hint: find the power of two below it, then the gap `2^(e−10)`.)

## Connects to
- [[pgvector]]
- [[Cosine Similarity]]
- [[Feature Normalisation]]
- [[Embeddings]]
- [[Relational Modelling]]
