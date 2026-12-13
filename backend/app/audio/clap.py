"""CLAP audio embeddings + zero-shot genre probabilities.

Framework-free logic (chunking, averaging, prompt ensembling, softmax) lives
here; the PyTorch model is behind the small ``ClapBackend`` protocol so tests
can inject a fake one and the 0.8 GB model only loads when really needed.

Why we chunk to 10 s ourselves: the checkpoint's feature extractor takes 10 s
inputs and handles longer audio with ``truncation="rand_trunc"`` (a RANDOM 10 s
crop). Passing 30 s would discard 2/3 of the audio and give a different
embedding on every run. Exact 10 s chunks are deterministic and use everything.
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from app.audio.errors import AudioTooShortError
from app.audio.genre_prompts import GENRE_LABELS, GENRE_PROMPTS

if TYPE_CHECKING:
    from app.core.config import Settings

CLAP_SAMPLE_RATE = 48_000  # the feature extractor rejects any other rate
CLAP_DIM = 512
CHUNK_SECONDS = 10.0  # the model's native input length (max_length_s)
MIN_TAIL_SECONDS = 5.0  # shorter leftovers are dropped (unless they're all we have)
GENRE_DIM = len(GENRE_LABELS)


class ClapBackend(Protocol):
    """What the embedder needs from a model. Outputs need not be normalised."""

    def embed_audio(self, chunks: list[np.ndarray]) -> np.ndarray: ...  # (n_chunks, dim)

    def embed_text(self, texts: list[str]) -> np.ndarray: ...  # (n_texts, dim)

    @property
    def logit_scale(self) -> float: ...  # learned softmax temperature (e^logit_scale_a)


@dataclass
class ClapResult:
    embedding: np.ndarray  # (CLAP_DIM,) float32, unit length
    genre_probs: np.ndarray  # float32, sums to 1, ordered like `genre_labels`
    genre_labels: tuple[str, ...]
    n_chunks: int

    def top_genres(self, k: int = 3) -> list[tuple[str, float]]:
        order = np.argsort(self.genre_probs)[::-1][:k]
        return [(self.genre_labels[i], round(float(self.genre_probs[i]), 4)) for i in order]


def l2_normalize(x: np.ndarray, axis: int = -1) -> np.ndarray:
    norm = np.linalg.norm(x, axis=axis, keepdims=True)
    return x / np.maximum(norm, 1e-12)


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max()  # subtract the max: same result, no overflow in exp
    e = np.exp(shifted)
    return e / e.sum()


def chunk_audio(
    y: np.ndarray,
    sr: int = CLAP_SAMPLE_RATE,
    chunk_seconds: float = CHUNK_SECONDS,
    min_tail_seconds: float = MIN_TAIL_SECONDS,
) -> list[np.ndarray]:
    """Split into consecutive chunks of exactly ``chunk_seconds`` (+ a long-enough tail)."""
    size = int(chunk_seconds * sr)
    chunks = [y[i : i + size] for i in range(0, y.size, size)]
    if len(chunks) > 1 and chunks[-1].size < min_tail_seconds * sr:
        chunks.pop()  # a 2 s tail would be loop-padded to 10 s and over-weighted
    return [c for c in chunks if c.size > 0]


class ClapEmbedder:
    """Thread-safe, lazily loaded CLAP analysis: windows -> embedding + genre probabilities."""

    @classmethod
    def from_settings(cls, settings: "Settings") -> "ClapEmbedder":
        def factory() -> ClapBackend:
            from app.audio.clap_hf import HFClapBackend  # torch is imported only here

            return HFClapBackend(
                settings.clap_model_id,
                settings.clap_model_revision,
                batch_size=settings.clap_batch_size,
                num_threads=settings.clap_num_threads,
            )

        return cls(factory)

    def __init__(
        self,
        backend_factory: Callable[[], ClapBackend],
        genre_prompts: dict[str, tuple[str, ...]] = GENRE_PROMPTS,
        min_seconds: float = 1.0,
    ) -> None:
        self._backend_factory = backend_factory
        self._genre_prompts = genre_prompts
        self._min_seconds = min_seconds
        self._backend: ClapBackend | None = None
        self._genre_matrix: np.ndarray | None = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._backend is not None

    def _ensure_loaded(self) -> tuple[ClapBackend, np.ndarray]:
        if self._backend is None or self._genre_matrix is None:
            with self._lock:  # double-checked: only the first caller pays the load cost
                if self._backend is None:
                    self._backend = self._backend_factory()
                if self._genre_matrix is None:
                    self._genre_matrix = self._build_genre_matrix(self._backend)
        return self._backend, self._genre_matrix

    def _build_genre_matrix(self, backend: ClapBackend) -> np.ndarray:
        """One unit vector per genre: the re-normalised mean of its prompt embeddings."""
        rows = []
        for prompts in self._genre_prompts.values():
            emb = l2_normalize(np.asarray(backend.embed_text(list(prompts)), dtype=np.float32))
            rows.append(l2_normalize(emb.mean(axis=0)))
        return np.stack(rows)  # (n_genres, dim)

    def warm_up(self) -> None:
        self._ensure_loaded()

    def analyze(self, windows: Sequence[np.ndarray]) -> ClapResult:
        """Windows of 48 kHz mono audio (the same windows librosa analyses)."""
        chunks = [c for w in windows for c in chunk_audio(np.asarray(w, dtype=np.float32))]
        if not chunks or sum(c.size for c in chunks) < self._min_seconds * CLAP_SAMPLE_RATE:
            raise AudioTooShortError("not enough audio for a CLAP embedding")
        backend, genre_matrix = self._ensure_loaded()

        chunk_emb = l2_normalize(np.asarray(backend.embed_audio(chunks), dtype=np.float32))
        embedding = l2_normalize(chunk_emb.mean(axis=0))  # centre of mass, back on the sphere

        # Zero-shot: cosine to each genre vector, sharpened by the learned temperature
        logits = backend.logit_scale * (genre_matrix @ embedding)
        probs = softmax(logits.astype(np.float64)).astype(np.float32)

        if not (np.all(np.isfinite(embedding)) and np.all(np.isfinite(probs))):
            raise AssertionError("CLAP produced non-finite values")
        return ClapResult(
            embedding=embedding.astype(np.float32),
            genre_probs=probs,
            genre_labels=tuple(self._genre_prompts),
            n_chunks=len(chunks),
        )
