"""The visitor IP comes from X-Forwarded-For only when a trusted proxy (Azure's ingress) sent it."""

from ipaddress import ip_network
from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import visitor_ip
from app.api.limits import VisitorLimiter
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_DATABASE_URL, stub_services
from tests.test_workflows import deployed_trusted_proxies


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


def azure_client(peer: str = "192.168.0.1", **overrides) -> TestClient:
    """The app with exactly the proxies `deploy.yml` sets, asked by Azure's ingress (`peer`)."""
    client = whoami_client(trusted_proxies=deployed_trusted_proxies(), **overrides)
    return TestClient(client.app, client=(peer, 50000))


def test_the_deployed_setting_tells_azures_visitors_apart():
    # 192.168.0.1 is the peer the live log showed (2026-12-21)
    with azure_client() as client:
        for ip in ("203.0.113.7", "198.51.100.4", "2001:db8::5"):
            r = client.get("/whoami", headers={"X-Forwarded-For": ip})
            assert r.json() == {"ip": ip}


def test_a_visitor_cannot_pick_their_address():
    # The ingress appends the real address after whatever the visitor sent
    with azure_client() as client:
        r = client.get("/whoami", headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.7"})
    assert r.json() == {"ip": "203.0.113.7"}


def test_an_internet_address_is_never_a_trusted_proxy():
    with azure_client(peer="203.0.113.99") as client:
        r = client.get("/whoami", headers={"X-Forwarded-For": "1.2.3.4"})
    assert r.json() == {"ip": "203.0.113.99"}
    for net in deployed_trusted_proxies():
        assert ip_network(net).is_private or ip_network(net).subnet_of(ip_network("100.64.0.0/10"))


def test_one_visitors_limit_leaves_the_others_alone():
    limiter = VisitorLimiter(per_minute=2, clock=lambda: 0.0)
    with azure_client() as client:

        @client.app.get("/spend")
        def spend(ip: Annotated[str, Depends(visitor_ip)]) -> bool:
            return limiter.allow(ip)

        def ask(ip: str) -> bool:
            return client.get("/spend", headers={"X-Forwarded-For": ip}).json()

        assert [ask("203.0.113.7") for _ in range(3)] == [True, True, False]
        assert ask("198.51.100.4") is True
