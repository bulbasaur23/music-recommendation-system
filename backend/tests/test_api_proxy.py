"""Task 11: the visitor IP comes from X-Forwarded-For only when a trusted proxy (Caddy) sent it."""

from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import visitor_ip
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services


def whoami_client(**overrides) -> TestClient:
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, **overrides
    )
    app = create_app(settings, services_factory=stub_services)

    @app.get("/whoami")
    def whoami(ip: Annotated[str, Depends(visitor_ip)]) -> dict:
        return {"ip": ip}

    return TestClient(app)


def test_forwarded_for_trusted_from_proxy():
    with whoami_client(trusted_proxies=["testclient"]) as client:
        r = client.get("/whoami", headers={"X-Forwarded-For": "203.0.113.7"})
    assert r.json() == {"ip": "203.0.113.7"}


def test_forged_forwarded_for_ignored():
    with whoami_client() as client:
        r = client.get("/whoami", headers={"X-Forwarded-For": "203.0.113.7"})
    assert r.json() == {"ip": "testclient"}
