"""Task 9: startup loading, the error shape, the index refresh thread."""

import threading
import time
from typing import Annotated

from fastapi import Depends, Query
from fastapi.testclient import TestClient

from app.api.deps import get_services
from app.api.errors import ApiError
from app.api.services import Services
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services, wait_for_services


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, environment="test", database_url=TEST_DATABASE_URL, **overrides)


def test_ready_is_503_until_services_load(db_engine):
    """The server answers while CLAP and the index load; `ready` says so."""
    go = threading.Event()

    def slow_factory(s, engine):
        go.wait(timeout=10)
        return stub_services(s)

    with TestClient(create_app(settings(), services_factory=slow_factory)) as client:
        assert client.get("/api/health").status_code == 200
        loading = client.get("/api/ready")
        assert loading.status_code == 503
        assert loading.json()["services"] == "loading"
        go.set()
        wait_for_services(client)
        assert client.get("/api/ready").status_code == 200


def test_failed_service_load_is_reported(db_engine):
    def broken(s, engine):
        raise RuntimeError("CLAP download failed")

    with TestClient(create_app(settings(), services_factory=broken)) as client:
        deadline = time.monotonic() + 5
        while client.app.state.services_error is None and time.monotonic() < deadline:
            time.sleep(0.01)
        response = client.get("/api/ready")
    assert response.status_code == 503
    assert response.json()["services"] == "failed"


def test_song_routes_say_starting_until_services_load():
    go = threading.Event()

    def slow_factory(s, engine):
        go.wait(timeout=10)
        return stub_services(s)

    app = create_app(settings(), services_factory=slow_factory)

    def needs_services(services: Annotated[Services, Depends(get_services)]):
        return {"ok": True}

    app.add_api_route("/api/needs-services", needs_services)
    with TestClient(app) as client:
        response = client.get("/api/needs-services")
        go.set()
    assert response.status_code == 503
    assert response.json()["error"] == "starting"


def test_api_error_has_the_error_shape():
    app = create_app(settings(), services_factory=stub_services)

    def boom():
        raise ApiError(404, "not_found", "We couldn't find that song.")

    app.add_api_route("/api/boom", boom)
    with TestClient(app) as client:
        response = client.get("/api/boom")
    assert response.status_code == 404
    assert response.json() == {"error": "not_found", "message": "We couldn't find that song."}


def test_invalid_parameters_are_422_with_the_error_shape():
    app = create_app(settings(), services_factory=stub_services)

    def echo(q: str = Query(min_length=2)):
        return {"q": q}

    app.add_api_route("/api/echo", echo)
    with TestClient(app) as client:
        response = client.get("/api/echo", params={"q": "x"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "invalid"
    assert "q" in body["message"]


def test_index_refresh_thread_stops_on_shutdown():
    app = create_app(settings(index_check_minutes=0.001), services_factory=stub_services)
    with TestClient(app) as client:
        services = wait_for_services(client)
        deadline = time.monotonic() + 5
        while services.index.refreshes < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert services.index.refreshes >= 2  # it checks on its own, repeatedly
        thread = app.state.refresh_thread
    thread.join(timeout=5)
    assert not thread.is_alive()


def test_warm_up_runs_a_full_analysis_so_clap_is_loaded():
    """The warm-up must get past librosa's minimum length, or CLAP never loads and the
    first visitor waits for it (found in the Task 9 live run)."""
    import tempfile
    from pathlib import Path

    import numpy as np

    from app.api.services import _warm_up
    from app.audio.clap import ClapEmbedder
    from app.ingest.pipeline import make_analyzer
    from tests.test_audio_clap import FakeBackend

    embedded = []

    class Backend512(FakeBackend):
        def embed_audio(self, chunks):
            embedded.append(len(chunks))
            return np.tile(np.eye(512)[0], (len(chunks), 1))

        def embed_text(self, texts):
            return np.tile(np.eye(512)[1], (len(texts), 1))

    before = set(Path(tempfile.gettempdir()).glob("musicrec-warmup-*"))
    assert _warm_up(make_analyzer(ClapEmbedder(Backend512))) is True
    assert embedded  # CLAP actually ran
    assert set(Path(tempfile.gettempdir()).glob("musicrec-warmup-*")) <= before


def test_failed_service_load_is_retried(db_engine):
    """Final review I3: one failed load (DB or Hub hiccup) must not need a manual restart."""
    calls = []

    def flaky(s, engine):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database not reachable yet")
        return stub_services(s)

    with TestClient(create_app(settings(services_retry_seconds=0.05), flaky)) as client:
        wait_for_services(client)
        assert client.get("/api/ready").status_code == 200
        assert client.app.state.services_error is None
    assert len(calls) == 2


def test_song_routes_say_unavailable_while_loading_keeps_failing(db_engine):
    def broken(s, engine):
        raise RuntimeError("CLAP download failed")

    with TestClient(create_app(settings(), services_factory=broken)) as client:
        deadline = time.monotonic() + 5
        while client.app.state.services_error is None and time.monotonic() < deadline:
            time.sleep(0.01)
        response = client.get("/api/search", params={"q": "hello"})
    assert response.status_code == 503
    assert response.json()["error"] == "unavailable"


def test_preview_refresh_route_is_gone(api):
    """The site plays no audio (user, 2026-12-19), so nothing repairs preview links."""
    paths = api.get("/openapi.json").json()["paths"]
    assert not any(path.startswith("/api/tracks") for path in paths)


def test_unexpected_error_has_the_error_shape():
    """A bug must not reach the site as a plain-text 500 it can't read."""
    app = create_app(settings(), services_factory=stub_services)

    def boom():
        raise RuntimeError("a bug")

    app.add_api_route("/api/boom", boom)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"] == "error"
    assert "a bug" not in body["message"]  # no internals in the answer
