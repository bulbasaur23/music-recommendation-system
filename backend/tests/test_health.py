from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services, wait_for_services


def test_health_returns_ok_with_version_and_environment(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "environment": "test"}


def test_unknown_route_returns_404(client):
    assert client.get("/api/does-not-exist").status_code == 404


def test_ready_returns_503_when_database_unreachable():
    # Port 1 refuses connections immediately: no DB needed for this test
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="postgresql+psycopg://x:x@127.0.0.1:1/none",
    )
    with TestClient(create_app(settings, services_factory=stub_services)) as client:
        wait_for_services(client)
        response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "unreachable",
        "services": "loaded",
        "release": "",
    }


def test_ready_returns_200_when_database_reachable(db_engine):
    settings = Settings(_env_file=None, environment="test", database_url=TEST_DATABASE_URL)
    with TestClient(create_app(settings, services_factory=stub_services)) as client:
        wait_for_services(client)
        response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "ok",
        "services": "loaded",
        "release": "",
    }


SHA = "fe80064400de00666f84e484b342783957f3d665"


def test_ready_names_the_release_the_deploy_set(db_engine):
    """Task 11 (Azure): the deploy waits until /api/ready says ready AND names the new commit,
    proof that the new version (not the previous one) is answering."""
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, release=SHA
    )
    with TestClient(create_app(settings, services_factory=stub_services)) as client:
        wait_for_services(client)
        response = client.get("/api/ready")
    assert response.json()["release"] == SHA


def test_not_ready_names_the_release_too():
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="postgresql+psycopg://x:x@127.0.0.1:1/none",
        release=SHA,
    )
    with TestClient(create_app(settings, services_factory=stub_services)) as client:
        wait_for_services(client)
        response = client.get("/api/ready")
    assert response.status_code == 503
    assert response.json()["release"] == SHA
