"""Task 11 (Azure): the site and the API live at different addresses, so every API answer
must let the site's origin read it, error answers included."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services

SITE = "https://segue.example.net"


def client() -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=TEST_DATABASE_URL,
        cors_origins=[SITE],
        upload_max_mb=1,
    )
    return TestClient(create_app(settings, services_factory=stub_services))


def test_the_site_origin_may_read_answers():
    response = client().get("/api/health", headers={"Origin": SITE})
    assert response.headers.get("access-control-allow-origin") == SITE


def test_other_origins_get_no_cors_header():
    response = client().get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_too_large_upload_answer_is_readable_by_the_site():
    """The body limit answers before the route runs; that answer needs the CORS header too,
    or the browser reports a network error instead of 'file too large'."""
    body = b"x" * (3 * 1024 * 1024)
    response = client().post(
        "/api/analyze/upload",
        headers={"Origin": SITE, "Content-Type": "multipart/form-data; boundary=b"},
        content=body,
    )
    assert response.status_code == 413
    assert response.headers.get("access-control-allow-origin") == SITE


def test_unexpected_error_answer_is_readable_by_the_site():
    """A 500 from a bug needs the CORS header too, or the browser hides it as a network
    error (and the site would take it for a sleeping server)."""
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, cors_origins=[SITE]
    )
    app = create_app(settings, services_factory=stub_services)

    def boom():
        raise RuntimeError("a bug")

    app.add_api_route("/api/boom", boom)
    response = TestClient(app, raise_server_exceptions=False).get(
        "/api/boom", headers={"Origin": SITE}
    )
    assert response.status_code == 500
    assert response.json()["error"] == "error"
    assert response.headers.get("access-control-allow-origin") == SITE
