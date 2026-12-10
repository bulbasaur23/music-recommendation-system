from app import __version__


def test_health_returns_ok_with_version_and_environment(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "environment": "test"}


def test_unknown_route_returns_404(client):
    assert client.get("/api/does-not-exist").status_code == 404
