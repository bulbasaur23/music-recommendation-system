"""Decode any audio file to mono float32 PCM with ffmpeg.

Why ffmpeg instead of ``librosa.load``: iTunes previews are AAC (.m4a), which
libsndfile can't decode, and librosa's audioread fallback is deprecated.
ffmpeg reads every common format, resamples/downmixes with high-quality
filters, and can SEEK (``-ss``/``-t``) so we decode only the windows we need.
"""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.audio.errors import AudioDecodeError

SAMPLE_RATE = 22_050  # Nyquist 11,025 Hz: enough for timbre/rhythm/harmony features


def _binary(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise AudioDecodeError(f"{name} is not installed or not on PATH")
    return path


@dataclass(frozen=True)
class AudioInfo:
    duration: float  # seconds
    channels: int


def _run(cmd: list[str], *, timeout: float, text: bool = False) -> subprocess.CompletedProcess:
    """Run ffmpeg/ffprobe; a file that makes it hang is a bad file, not a crash."""
    try:
        return subprocess.run(cmd, capture_output=True, text=text, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        name = Path(cmd[0]).stem
        raise AudioDecodeError(f"{name} took too long (over {timeout:g} s)") from exc


def probe(path: str | Path) -> AudioInfo:
    """Duration and channel count from the container metadata (no decoding)."""
    result = _run(
        [
            _binary("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "format=duration:stream=channels",
            "-of",
            "json",
            str(path),
        ],
        text=True,
        timeout=30,
    )
    try:
        data = json.loads(result.stdout)
        return AudioInfo(
            duration=float(data["format"]["duration"]),
            channels=int(data["streams"][0]["channels"]),
        )
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        detail = result.stderr.strip().splitlines()[-1:] or ["no audio stream in file"]
        raise AudioDecodeError(f"cannot read audio metadata: {detail[0]}") from exc


def probe_duration(path: str | Path) -> float:
    return probe(path).duration


def decode(
    path: str | Path,
    sr: int = SAMPLE_RATE,
    offset: float = 0.0,
    duration: float | None = None,
    channels: int | None = None,
) -> np.ndarray:
    """Decode [offset, offset+duration) seconds to a mono float32 array in [-1, 1].

    Downmixing is done HERE (mean of channels), not with ffmpeg's ``-ac 1``:
    ffmpeg's default matrix mixes at -3 dB per channel, so identical L/R comes
    out 3 dB louder than the same audio stored as mono, skewing loudness features.
    """
    if channels is None:
        channels = probe(path).channels
    cmd = [_binary("ffmpeg"), "-nostdin", "-v", "error"]
    if offset > 0:
        cmd += ["-ss", f"{offset:.3f}"]  # before -i: fast input seeking
    cmd += ["-i", str(path)]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-f", "f32le", "-acodec", "pcm_f32le", "-ar", str(sr), "-"]  # keep channels

    result = _run(cmd, timeout=120)
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip().splitlines()
        raise AudioDecodeError(f"ffmpeg failed: {message[-1] if message else 'unknown error'}")
    samples = np.frombuffer(result.stdout, dtype=np.float32)
    usable = samples.size - samples.size % channels  # interleaved L R L R ...
    if usable == 0:
        raise AudioDecodeError("decoded audio is empty")
    # mean() returns a new writable array (frombuffer's view is read-only)
    return samples[:usable].reshape(-1, channels).mean(axis=1, dtype=np.float32)
