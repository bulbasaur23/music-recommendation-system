"""POST /api/analyze/upload (Task 9): analysed for one visitor, never stored, deleted."""

import io
import tempfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from sqlalchemy import func, select

from app.audio.clap import ClapEmbedder
from app.db.models import Track
from app.ingest.pipeline import make_analyzer
from tests.conftest import make_api
from tests.ingest_fakes import FakeItunes
from tests.test_audio_clap import FakeBackend

URL = "/api/analyze/upload"


class Backend512(FakeBackend):
    """CLAP stand-in with the real 512 dims."""

    def embed_audio(self, chunks):
        return np.tile(np.eye(512)[0], (len(chunks), 1))

    def embed_text(self, texts):
        return np.tile(np.eye(512)[1], (len(texts), 1))


def wav_bytes(seconds: float = 40.0) -> bytes:
    sr = 22_050
    t = np.arange(int(seconds * sr)) / sr
    buf = io.BytesIO()
    sf.write(buf, 0.3 * np.sin(2 * np.pi * 440 * t), sr, format="WAV")
    return buf.getvalue()


def our_temp_files() -> set[Path]:
    return set(Path(tempfile.gettempdir()).glob("musicrec-*"))


@pytest.fixture
def upload_api(db_session_factory, api_settings):
    """The app with the real analyser (librosa + ffmpeg) and a fake CLAP backend."""
    analyzer = make_analyzer(ClapEmbedder(Backend512))
    before = our_temp_files()
    with make_api(db_session_factory, FakeItunes(), analyzer, api_settings) as client:
        yield client
    assert our_temp_files() <= before, "an upload's temp file was left behind"


def count_tracks(sessions) -> int:
    with sessions() as s:
        return s.scalar(select(func.count()).select_from(Track))


def test_upload_is_analysed_and_cached_not_stored(upload_api, db_session_factory):
    response = upload_api.post(URL, files={"file": ("song.wav", wav_bytes(), "audio/wav")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["stored"] is False and body["track_id"] is None and body["song"] is None
    groups = upload_api.app.state.services.cache.get(body["analysis_id"])
    assert set(groups) == {"timbre", "rhythm", "harmony", "dynamics", "genre", "clap"}
    assert count_tracks(db_session_factory) == 0


def test_upload_over_the_limit_is_413(db_session_factory, api_settings):
    settings = api_settings.model_copy(update={"upload_max_mb": 1})
    with make_api(db_session_factory, FakeItunes(), lambda p: None, settings) as api:
        big = b"\0" * (2 * 1024 * 1024)
        response = api.post(URL, files={"file": ("big.wav", big, "audio/wav")})
    assert response.status_code == 413
    assert response.json()["error"] == "too_large"


def test_upload_without_content_length_is_still_capped(db_session_factory, api_settings):
    settings = api_settings.model_copy(update={"upload_max_mb": 1})
    boundary = "xyzzy"

    def chunked():
        yield (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            'filename="big.wav"\r\nContent-Type: audio/wav\r\n\r\n'
        ).encode()
        for _ in range(40):  # 40 x 64 KiB = 2.5 MiB, never announced up front
            yield b"\0" * 65_536
        yield f"\r\n--{boundary}--\r\n".encode()

    with make_api(db_session_factory, FakeItunes(), lambda p: None, settings) as api:
        response = api.post(
            URL,
            content=chunked(),
            headers={"content-type": f"multipart/form-data; boundary={boundary}"},
        )
    assert response.status_code == 413
    assert response.json()["error"] == "too_large"


def test_not_audio_is_422_bad_audio(upload_api):
    response = upload_api.post(URL, files={"file": ("notes.wav", b"not audio " * 500, "audio/wav")})
    assert response.status_code == 422
    assert response.json()["error"] == "bad_audio"


def test_empty_upload_is_422(upload_api):
    response = upload_api.post(URL, files={"file": ("empty.wav", b"", "audio/wav")})
    assert response.status_code == 422
    assert response.json()["error"] == "bad_audio"
    # nothing was analysed, so the visitor's allowance is untouched
    assert "testclient" not in upload_api.app.state.services.limiter._buckets


def test_missing_file_is_422_invalid(upload_api):
    response = upload_api.post(URL, data={"other": "x"})
    assert response.status_code == 422
    assert response.json()["error"] == "invalid"
