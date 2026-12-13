"""The real CLAP model (0.8 GB download on first run) + live iTunes previews.

Deselected by default; run with ``uv run pytest -m slow``.
"""

import time

import numpy as np
import pytest

from app.audio.analyze import GROUP_DIMS, analyze_file
from app.audio.clap import CLAP_SAMPLE_RATE, ClapEmbedder
from app.core.config import Settings
from app.itunes.client import ItunesClient
from tests.audio_signals import white_noise

pytestmark = pytest.mark.slow
SR = CLAP_SAMPLE_RATE


@pytest.fixture(scope="module")
def embedder():
    e = ClapEmbedder.from_settings(Settings())
    e.warm_up()
    return e


@pytest.fixture(scope="module")
def backend(embedder):
    return embedder._backend


def test_embedding_is_512d_unit_length_and_deterministic(embedder):
    t = np.arange(30 * SR) / SR
    y = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

    first, second = embedder.analyze([y]), embedder.analyze([y])

    assert first.embedding.shape == (512,)
    assert np.linalg.norm(first.embedding) == pytest.approx(1.0, abs=1e-5)
    assert first.n_chunks == 3
    # rand_trunc would make this differ run to run; our exact 10 s chunks don't
    np.testing.assert_array_equal(first.embedding, second.embedding)


def test_learned_temperature_is_loaded_from_the_checkpoint(backend):
    # initialised at 1/0.07 = 14.3 before training; the trained value differs
    assert 1.0 < backend.logit_scale <= 100.0
    assert backend.logit_scale != pytest.approx(14.2857, abs=1e-3)


def test_text_and_audio_share_one_space(backend):
    """Zero-shot sanity: a tone matches 'tone' text, noise matches 'noise' text."""
    prompts = {
        "tone": ("a pure sine wave tone", "a steady electronic beep"),
        "noise": ("white noise", "loud static hiss"),
    }
    zero_shot = ClapEmbedder(lambda: backend, genre_prompts=prompts)
    t = np.arange(10 * SR) / SR
    tone = (0.3 * np.sin(2 * np.pi * 1000 * t)).astype(np.float32)
    noise = white_noise(10, amp=0.3, sr=SR)

    assert zero_shot.analyze([tone]).top_genres(1)[0][0] == "tone"
    assert zero_shot.analyze([noise]).top_genres(1)[0][0] == "noise"


@pytest.mark.parametrize(
    ("query", "expected_any"),
    [
        ("master of puppets metallica", {"Metal", "Rock"}),
        ("moonlight sonata beethoven", {"Classical", "Soundtrack"}),
    ],
)
def test_real_previews_get_sensible_genres(embedder, query, expected_any):
    with ItunesClient() as itunes:
        track = itunes.search(query, limit=3)[0]
        with itunes.download_preview(str(track.preview_url)) as path:
            start = time.perf_counter()
            features = analyze_file(path, embedder=embedder)
            elapsed = time.perf_counter() - start

    for group, vector in features.groups.items():
        assert vector.shape == (GROUP_DIMS[group],)
        assert np.all(np.isfinite(vector))
    top3 = [label for label, _ in features.raw["genre_top3"]]
    print(
        f"\n{track.artist} - {track.title} (iTunes: {track.itunes_genre}): "
        f"{features.raw['genre_top3']} | full analysis {elapsed:.2f}s"
    )
    assert expected_any & set(top3)
