"""Decoding with ffmpeg: formats, resampling, seeking, errors. Needs ffmpeg on PATH."""

import os
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from app.audio.analyze import analyze_file
from app.audio.errors import AudioDecodeError
from app.audio.loading import SAMPLE_RATE, decode, probe, probe_duration

if shutil.which("ffmpeg") is None:  # skip locally, fail in CI
    if os.environ.get("CI"):
        raise RuntimeError("ffmpeg is required in CI")
    pytest.skip("ffmpeg not installed", allow_module_level=True)


@pytest.fixture
def stereo_wav(tmp_path):
    """10 s, 44.1 kHz STEREO 440 Hz: decode must resample to 22.05 kHz and downmix."""
    sr = 44_100
    t = np.arange(10 * sr) / sr
    mono = 0.5 * np.sin(2 * np.pi * 440 * t)
    path = tmp_path / "tone.wav"
    sf.write(path, np.stack([mono, mono], axis=1), sr)
    return path


def test_decode_resamples_and_downmixes(stereo_wav):
    y = decode(stereo_wav)
    assert y.dtype == np.float32 and y.ndim == 1
    assert y.size == pytest.approx(10 * SAMPLE_RATE, rel=0.001)
    # True average of L and R: ffmpeg's own -ac 1 would give 0.707 (+3 dB)
    assert np.abs(y).max() == pytest.approx(0.5, abs=0.01)


def test_mono_and_stereo_versions_of_the_same_audio_decode_identically(tmp_path):
    sr = 22_050
    x = 0.5 * np.sin(2 * np.pi * 440 * np.arange(5 * sr) / sr)
    sf.write(tmp_path / "mono.wav", x, sr)
    sf.write(tmp_path / "stereo.wav", np.stack([x, x], axis=1), sr)

    np.testing.assert_allclose(
        decode(tmp_path / "mono.wav"), decode(tmp_path / "stereo.wav"), atol=1e-4
    )


def test_decode_seeks_to_a_window(stereo_wav):
    y = decode(stereo_wav, offset=3.0, duration=4.0)
    assert y.size == pytest.approx(4 * SAMPLE_RATE, rel=0.001)


def test_probe_reads_duration_and_channels(stereo_wav):
    info = probe(stereo_wav)
    assert info.duration == pytest.approx(10.0, abs=0.01)
    assert info.channels == 2
    assert probe_duration(stereo_wav) == info.duration


def test_decodes_aac_m4a_like_itunes_previews(stereo_wav, tmp_path):
    m4a = tmp_path / "tone.m4a"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(stereo_wav), "-c:a", "aac", "-b:a", "128k", str(m4a)],
        check=True,
    )
    y = decode(m4a)
    assert y.size == pytest.approx(10 * SAMPLE_RATE, rel=0.01)


@pytest.mark.parametrize(
    ("suffix", "codec"),
    [("mp3", "libmp3lame"), ("ogg", "libvorbis"), ("opus", "libopus"), ("flac", "flac")],
)
def test_every_upload_format_decodes(stereo_wav, tmp_path, suffix, codec):
    """Task 10 stage 5: the Upload menu lists only formats proven here (WAV and M4A above)."""
    encoded = tmp_path / f"tone.{suffix}"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(stereo_wav), "-c:a", codec, str(encoded)], check=True
    )
    y = decode(encoded)
    assert y.dtype == np.float32 and y.ndim == 1
    assert y.size == pytest.approx(decode(stereo_wav).size, rel=0.05)
    assert probe(encoded).duration == pytest.approx(10.0, abs=0.1)


def test_garbage_file_raises_decode_error(tmp_path):
    bad = tmp_path / "not_audio.mp3"
    bad.write_bytes(b"this is not audio at all" * 100)
    with pytest.raises(AudioDecodeError):
        decode(bad)
    with pytest.raises(AudioDecodeError):
        probe_duration(bad)


def test_analyze_file_plans_windows_and_extracts(tmp_path):
    """A 100 s file -> windows at 10 s and 60 s, decoded separately, averaged."""
    sr = 22_050
    t = np.arange(100 * sr) / sr
    path = tmp_path / "long.wav"
    sf.write(path, 0.3 * np.sin(2 * np.pi * 440 * t), sr)

    features = analyze_file(path)

    assert features.raw["window_offsets"] == [10.0, 60.0]
    assert features.raw["n_windows"] == 2
    assert features.raw["seconds_analysed"] == pytest.approx(60.0, abs=0.1)
    assert features.raw["track_seconds"] == pytest.approx(100.0, abs=0.1)


def test_analyze_file_with_clap_produces_all_six_db_groups(tmp_path):
    """librosa windows at 22,050 Hz + CLAP windows at 48 kHz, from one probe."""
    from app.audio.analyze import GROUP_DIMS
    from app.db.models import FEATURE_GROUPS
    from tests.test_audio_clap import FakeBackend

    sr = 44_100
    t = np.arange(40 * sr) / sr
    path = tmp_path / "song.wav"
    sf.write(path, 0.3 * np.sin(2 * np.pi * 440 * t), sr)

    seen_rates = []

    class RecordingBackend(FakeBackend):
        def embed_audio(self, chunks):
            seen_rates.append([c.size for c in chunks])
            return np.tile(np.eye(512)[0], (len(chunks), 1))

        def embed_text(self, texts):
            return np.tile(np.eye(512)[1], (len(texts), 1))

    from app.audio.clap import ClapEmbedder

    features = analyze_file(path, embedder=ClapEmbedder(RecordingBackend))

    assert set(features.groups) == set(FEATURE_GROUPS) == set(GROUP_DIMS)
    for group, vector in features.groups.items():
        assert vector.shape == (GROUP_DIMS[group],), group
    # 40 s -> one centred 30 s window -> three 10 s chunks of 48 kHz audio
    assert seen_rates == [[480_000, 480_000, 480_000]]
    assert features.raw["clap_chunks"] == 3
    assert len(features.raw["genre_top3"]) == 3


def test_files_with_too_many_channels_are_refused_before_decoding(tmp_path, monkeypatch):
    """Task 9 review: decoding keeps every channel until the downmix, so a file with
    hundreds of channels could use gigabytes per window. Refuse it after the probe."""
    from app.audio import analyze as analyze_module

    sr = 22_050
    tone = 0.1 * np.sin(2 * np.pi * 440 * np.arange(5 * sr) / sr)
    path = tmp_path / "ten_channels.wav"
    sf.write(path, np.tile(tone[:, None], (1, 10)), sr)
    assert probe(path).channels == 10

    decoded = []
    monkeypatch.setattr(analyze_module, "decode", lambda *a, **k: decoded.append(a))
    with pytest.raises(AudioDecodeError, match="channels"):
        analyze_file(path)
    assert decoded == []  # nothing was decoded


@pytest.mark.parametrize("call", [lambda p: probe(p), lambda p: decode(p, channels=2)])
def test_ffmpeg_timeout_is_a_decode_error(call, tmp_path, monkeypatch):
    """A file that makes ffmpeg/ffprobe hang is a bad file (422 bad_audio), not a crash."""

    def hang(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout", 1))

    monkeypatch.setattr("app.audio.loading.subprocess.run", hang)
    with pytest.raises(AudioDecodeError, match="took too long"):
        call(tmp_path / "song.m4a")
