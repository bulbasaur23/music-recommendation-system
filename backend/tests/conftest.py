import os
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.api.analysis_cache import AnalysisCache
from app.api.deps import get_session_factory
from app.api.limits import AnalysisGate, VisitorLimiter
from app.api.services import Services
from app.core.config import Settings
from app.ingest.pipeline import Ingestor
from app.main import create_app
from app.similarity.live import LiveIndex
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
    with TestClient(create_app(settings, services_factory=stub_services)) as c:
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


# ---------------------------------------------------------------- API (Task 9)


class FakeNow:
    """A settable wall clock for `Services.clock` (last_used_at, preview_missing_at)."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class StubIndex:
    """Stands in for LiveIndex where a test needs no catalog."""

    def __init__(self) -> None:
        self.refreshes = 0

    def refresh_if_changed(self) -> bool:
        self.refreshes += 1
        return False


def stub_services(settings: Settings, engine=None) -> Services:
    """Services for tests that never touch songs (health, startup, error shape)."""
    return Services(
        sessions=None,
        itunes=None,
        ingestor=None,
        analyze=None,
        index=StubIndex(),
        cache=AnalysisCache(60, 10),
        gate=AnalysisGate(0),
        limiter=VisitorLimiter(5),
        itunes_limiter=VisitorLimiter(10),
        settings=settings,
        clock=FakeNow(),
    )


def wait_for_services(client: TestClient, timeout: float = 10) -> Services:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        services = client.app.state.services
        if services is not None:
            return services
        time.sleep(0.01)  # a failed load is retried, so an error alone isn't final
    if client.app.state.services_error is not None:
        raise client.app.state.services_error
    raise TimeoutError("services did not load")


@pytest.fixture
def api_settings() -> Settings:
    return Settings(_env_file=None, environment="test", database_url=TEST_DATABASE_URL)


@contextmanager
def make_api(sessions, itunes, analyzer, settings: Settings):
    """The real app over `sessions`, with fake iTunes and analyser; services loaded."""

    def factory(s: Settings, engine) -> Services:
        index = LiveIndex(sessions)
        index.load()
        return Services(
            sessions=sessions,
            itunes=itunes,
            ingestor=Ingestor(sessions, itunes, analyzer),
            analyze=analyzer,
            index=index,
            cache=AnalysisCache(s.analysis_cache_ttl_minutes * 60, s.analysis_cache_max),
            gate=AnalysisGate(s.analysis_max_waiting),
            limiter=VisitorLimiter(s.visitor_analyses_per_minute),
            itunes_limiter=VisitorLimiter(s.visitor_itunes_per_minute),
            settings=s,
            clock=FakeNow(),
        )

    app = create_app(settings, services_factory=factory)
    app.dependency_overrides[get_session_factory] = lambda: sessions  # /api/map: same DB view
    with TestClient(app) as client:
        wait_for_services(client)
        yield client


@pytest.fixture
def api(db_session_factory, itunes, analyzer, api_settings):
    """The real app over the rolled-back test DB, with fake iTunes and analyser.

    Songs added to the DB after startup reach the index via `services.index.load()`.
    """
    with make_api(db_session_factory, itunes, analyzer, api_settings) as client:
        yield client


@pytest.fixture
def committing_sessions(db_engine):
    """Real commits on separate connections: threads must never share one connection,
    so the rolled-back single-connection fixture can't be used here."""

    def wipe():
        with db_engine.begin() as conn:
            conn.execute(text("TRUNCATE tracks, ingest_runs, failed_ingests CASCADE"))

    wipe()
    yield sessionmaker(bind=db_engine, expire_on_commit=False)
    wipe()
