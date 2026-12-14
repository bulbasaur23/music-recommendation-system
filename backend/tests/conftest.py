import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.ingest.pipeline import Ingestor
from app.main import create_app
from tests.ingest_fakes import FakeAnalyzer, FakeItunes

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "MUSICREC_TEST_DATABASE_URL",
    "postgresql+psycopg://musicrec:musicrec@localhost:5435/musicrec_test",
)


@pytest.fixture
def settings() -> Settings:
    # _env_file=None: tests must not depend on a developer's local .env
    return Settings(_env_file=None, environment="test", log_json=True)


@pytest.fixture
def client(settings: Settings):
    # "with" runs the lifespan (startup/shutdown) just like a real server
    with TestClient(create_app(settings)) as c:
        yield c


# ---------------------------------------------------------------- database


def _ensure_database_exists(url: str) -> None:
    """Create the test database if missing (connects to the default 'postgres' DB)."""
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": target.database},
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        admin.dispose()


def _alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["database_url"] = url
    cfg.attributes["configure_logger"] = False  # keep our test logging untouched
    return cfg


@pytest.fixture(scope="session")
def db_engine():
    """A freshly migrated test database (once per test run).

    No Postgres running? Skip DB tests locally, but FAIL in CI so a broken
    database setup can never pass silently.
    """
    try:
        _ensure_database_exists(TEST_DATABASE_URL)
    except OperationalError as exc:
        message = f"Postgres not reachable at {TEST_DATABASE_URL}: start `docker compose up -d db`"
        if os.environ.get("CI"):
            pytest.fail(f"{message} ({exc})")
        pytest.skip(message)

    cfg = _alembic_config(TEST_DATABASE_URL)
    command.downgrade(cfg, "base")  # start from empty, proving downgrade works
    command.upgrade(cfg, "head")

    engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine) -> Session:
    """A session inside a transaction that is rolled back after each test.

    ``create_savepoint`` lets test code call session.commit() (and recover from
    IntegrityErrors) while the outer transaction still discards everything.
    """
    connection = db_engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def db_session_factory(db_engine) -> sessionmaker[Session]:
    """A sessionmaker for code that opens its own sessions (e.g. the Ingestor).

    Every session it makes joins one outer transaction (commits become savepoint
    releases), and the whole thing is rolled back after the test.
    """
    connection = db_engine.connect()
    outer = connection.begin()
    factory = sessionmaker(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield factory
    finally:
        outer.rollback()
        connection.close()


# ------------------------------------------------------------ ingestion fakes


@pytest.fixture
def itunes() -> FakeItunes:
    return FakeItunes()


@pytest.fixture
def analyzer() -> FakeAnalyzer:
    return FakeAnalyzer()


@pytest.fixture
def ingestor(db_session_factory, itunes, analyzer) -> Ingestor:
    return Ingestor(db_session_factory, itunes, analyzer)
