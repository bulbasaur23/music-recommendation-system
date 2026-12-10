import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    # _env_file=None: tests must not depend on a developer's local .env
    return Settings(_env_file=None, environment="test", log_json=True)


@pytest.fixture
def client(settings: Settings):
    # "with" runs the lifespan (startup/shutdown) just like a real server
    with TestClient(create_app(settings)) as c:
        yield c
