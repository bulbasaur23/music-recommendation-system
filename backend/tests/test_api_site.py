"""Task 11: in production the API also serves the built React site from the same address."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>SEGUE-INDEX</html>", encoding="utf-8")
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    return tmp_path


def client_for(dist: Path | None) -> TestClient:
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, frontend_dist=dist
    )
    return TestClient(create_app(settings, services_factory=stub_services))


def test_client_route_falls_back_to_index(dist):
    with client_for(dist) as client:
        r = client.get("/search?song=389")
    assert r.status_code == 200
    assert "SEGUE-INDEX" in r.text
    assert "no-cache" in r.headers["cache-control"]


def test_root_serves_index(dist):
    with client_for(dist) as client:
        r = client.get("/")
    assert r.status_code == 200
    assert "SEGUE-INDEX" in r.text


def test_hashed_asset_is_cached_long(dist):
    with client_for(dist) as client:
        r = client.get("/assets/app-abc123.js")
    assert r.status_code == 200
    assert "max-age=31536000" in r.headers["cache-control"]
    assert "immutable" in r.headers["cache-control"]


def test_top_level_file_is_served(dist):
    with client_for(dist) as client:
        r = client.get("/favicon.svg")
    assert r.status_code == 200
    assert r.text == "<svg/>"


def test_unknown_api_path_stays_json_404(dist):
    with client_for(dist) as client:
        r = client.get("/api/nope")
    assert r.status_code == 404
    assert "error" in r.json()
    assert "SEGUE-INDEX" not in r.text


def test_missing_asset_is_404_not_index(dist):
    with client_for(dist) as client:
        r = client.get("/assets/missing.js")
    assert r.status_code == 404
    assert "SEGUE-INDEX" not in r.text


def test_path_outside_dist_is_not_served(dist, tmp_path):
    (tmp_path.parent / "secret.txt").write_text("nope", encoding="utf-8")
    with client_for(dist) as client:
        r = client.get("/..%2Fsecret.txt")
    assert "nope" not in r.text


def test_api_still_works_with_site(dist):
    with client_for(dist) as client:
        assert client.get("/api/health").json()["status"] == "ok"


def test_no_site_without_setting():
    with client_for(None) as client:
        assert client.get("/search").status_code == 404


def test_api_only_tells_crawlers_to_stay_away():
    """Task 11 (Azure): the API sleeps when idle; a crawler must not wake it."""
    response = client_for(None).get("/robots.txt")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "User-agent: *\nDisallow: /\n"


def test_site_mode_has_no_blanket_disallow(dist):
    """When the same app also serves the site, the site must stay crawlable."""
    response = client_for(dist).get("/robots.txt")
    assert "Disallow: /\n" not in response.text
