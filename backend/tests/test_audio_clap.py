"""CLAP embedder logic with a fake backend (no PyTorch, no model download)."""

import threading

import numpy as np
import pytest

from app.audio.clap import (
    CLAP_SAMPLE_RATE,
    ClapEmbedder,
    chunk_audio,
    l2_normalize,
    softmax,
)
from app.audio.errors import AudioTooShortError
from app.audio.genre_prompts import GENRE_LABELS, GENRE_PROMPTS
from app.itunes.genres import SEED_GENRES

SR = CLAP_SAMPLE_RATE


def seconds(s: float, value: float = 0.1) -> np.ndarray:
    return np.full(int(s * SR), value, dtype=np.float32)


class FakeBackend:
    """3-D toy space. Axis 0 = 'loud', axis 1 = 'quiet', axis 2 = unused.

    Audio chunks map to [mean amplitude, 1 - mean amplitude, 0]; texts mentioning
    'loud' or 'quiet' map to that axis. Records every call for assertions.
    """

    def __init__(self, logit_scale: float = 10.0) -> None:
        self._scale = logit_scale
        self.audio_calls: list[list[int]] = []
        self.text_calls: list[list[str]] = []

    def embed_audio(self, chunks):
        self.audio_calls.append([c.size for c in chunks])
        return np.array([[c.mean(), 1 - c.mean(), 0.0] for c in chunks]) * 7  # unnormalised

    def embed_text(self, texts):
        self.text_calls.append(list(texts))
        rows = []
        for t in texts:
            v = [1.0, 0, 0] if "loud" in t else [0, 1.0, 0] if "quiet" in t else [0, 0, 1.0]
            rows.append(np.array(v) + (0.1 if "extra" in t else 0.0))  # phrasing noise
        return np.array(rows) * 3

    @property
    def logit_scale(self) -> float:
        return self._scale


TOY_PROMPTS = {"Loud": ("loud music", "loud extra"), "Quiet": ("quiet music", "quiet extra")}


def make(backend: FakeBackend | None = None, prompts=TOY_PROMPTS):
    backend = backend or FakeBackend()
    calls = []

    def factory():
        calls.append(1)
        return backend

    return ClapEmbedder(factory, genre_prompts=prompts), backend, calls


# ----------------------------------------------------------------- chunking


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        (30.0, [10.0, 10.0, 10.0]),  # a preview window: three full chunks
        (25.0, [10.0, 10.0, 5.0]),  # 5 s tail is long enough to keep
        (23.0, [10.0, 10.0]),  # 3 s tail dropped (would be loop-padded and over-weighted)
        (4.0, [4.0]),  # the only audio we have: kept, the model loop-pads it
        (0.0, []),
    ],
)
def test_chunk_audio(total, expected):
    chunks = chunk_audio(seconds(total))
    assert [c.size / SR for c in chunks] == expected


# ---------------------------------------------------------- lazy + threads


def test_model_loads_lazily_and_only_once():
    embedder, backend, calls = make()
    assert calls == [] and not embedder.loaded  # constructing is free

    embedder.analyze([seconds(10)])
    embedder.analyze([seconds(10)])
    assert calls == [1]
    assert len(backend.text_calls) == 2  # genre prompts embedded once (one call per genre)


def test_concurrent_first_requests_load_the_model_once():
    embedder, _, calls = make()
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        embedder.analyze([seconds(10)])

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == [1]


# ------------------------------------------------------------------- maths


def test_embedding_is_the_renormalised_mean_of_chunk_embeddings():
    embedder, backend, _ = make()
    loud, quiet = seconds(10, value=0.9), seconds(10, value=0.1)

    result = embedder.analyze([np.concatenate([loud, quiet])])

    assert backend.audio_calls == [[10 * SR, 10 * SR]]  # both chunks in ONE batch
    chunk_vectors = l2_normalize(np.array([[0.9, 0.1, 0], [0.1, 0.9, 0]]))
    expected = l2_normalize(chunk_vectors.mean(axis=0))
    np.testing.assert_allclose(result.embedding, expected, atol=1e-6)
    assert np.linalg.norm(result.embedding) == pytest.approx(1.0)
    assert result.embedding.dtype == np.float32
    assert result.n_chunks == 2


def test_windows_are_chunked_independently():
    embedder, backend, _ = make()
    embedder.analyze([seconds(30), seconds(30)])  # two upload windows
    assert backend.audio_calls == [[10 * SR] * 6]


def test_zero_shot_picks_the_matching_genre_and_probabilities_sum_to_one():
    embedder, _, _ = make()
    loud = embedder.analyze([seconds(10, value=0.95)])
    quiet = embedder.analyze([seconds(10, value=0.05)])

    assert loud.top_genres(1)[0][0] == "Loud"
    assert quiet.top_genres(1)[0][0] == "Quiet"
    assert loud.genre_probs.sum() == pytest.approx(1.0)


def test_prompt_ensembling_averages_normalised_prompt_embeddings():
    embedder, backend, _ = make()
    embedder.warm_up()
    matrix = embedder._genre_matrix

    loud_prompts = l2_normalize(np.array([[1.0, 0, 0], [1.1, 0.1, 0.1]]))
    np.testing.assert_allclose(matrix[0], l2_normalize(loud_prompts.mean(axis=0)), atol=1e-6)
    assert np.linalg.norm(matrix, axis=1) == pytest.approx([1.0, 1.0])


def test_higher_temperature_scale_gives_sharper_probabilities():
    audio = [seconds(10, value=0.7)]
    soft, _, _ = make(FakeBackend(logit_scale=1.0))
    sharp, _, _ = make(FakeBackend(logit_scale=50.0))

    p_soft = soft.analyze(audio).genre_probs.max()
    p_sharp = sharp.analyze(audio).genre_probs.max()
    assert 0.5 < p_soft < 0.7  # cosines are close together: unsure
    assert p_sharp > 0.99  # same cosines x 50: confident


def test_softmax_is_stable_for_large_logits():
    p = softmax(np.array([1000.0, 999.0]))  # naive exp(1000) overflows to inf
    assert np.all(np.isfinite(p))
    assert p[0] == pytest.approx(1 / (1 + np.exp(-1)))


def test_too_little_audio_is_rejected():
    embedder, _, calls = make()
    with pytest.raises(AudioTooShortError):
        embedder.analyze([seconds(0.5)])
    with pytest.raises(AudioTooShortError):
        embedder.analyze([])
    assert calls == []  # rejected before loading the model


def test_top_genres_are_sorted_by_probability():
    embedder, _, _ = make()
    top = embedder.analyze([seconds(10, value=0.8)]).top_genres(2)
    assert [label for label, _ in top] == ["Loud", "Quiet"]
    assert top[0][1] > top[1][1]


# --------------------------------------------------------------- prompts


def test_genre_prompts_cover_exactly_the_seed_genres():
    assert set(GENRE_LABELS) == set(SEED_GENRES.values())
    assert all(len(prompts) >= 2 for prompts in GENRE_PROMPTS.values())


def test_hf_backend_disables_safetensors_auto_conversion():
    """Loading a .bin must not trigger a download from the converter bot's unmerged PR."""
    import os

    pytest.importorskip("torch")
    import app.audio.clap_hf  # noqa: F401  (import sets the switch)

    assert os.environ["DISABLE_SAFETENSORS_CONVERSION"] == "1"
