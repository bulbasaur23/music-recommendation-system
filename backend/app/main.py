"""FastAPI application factory.

Run locally:  uv run uvicorn app.main:app --reload
"""

import logging
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import Engine
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import __version__
from app.api.body_limit import BodyLimitMiddleware
from app.api.errors import UnhandledErrorMiddleware, install_error_handlers
from app.api.map_cache import MapCache
from app.api.routes import analyze, health, recommendations, search
from app.api.routes import map as map_route
from app.api.services import Services, build_services
from app.api.site import install_site
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import make_engine, make_session_factory

logger = logging.getLogger(__name__)

ServicesFactory = Callable[[Settings, Engine], Services]
MIB = 1024 * 1024
MAX_RETRY_SECONDS = 600  # a failed startup load is retried at least every 10 min
FORM_OVERHEAD_BYTES = 64 * 1024  # multipart boundaries and part headers around the file


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    factory: ServicesFactory = app.state.services_factory
    # The connection pool connects lazily, on first use.
    app.state.engine = make_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.services = None
    app.state.services_error = None
    stop = threading.Event()

    def load_services() -> None:
        # CLAP + the whole catalog take a while: load in the background, so the server
        # answers /api/health at once and /api/ready says "loading" meanwhile. A failure
        # (database or model download briefly unreachable) is retried with a doubling
        # pause, so a hiccup at startup never needs a manual restart.
        delay = settings.services_retry_seconds
        while True:
            try:
                services = factory(settings, app.state.engine)
                break
            except Exception as exc:
                logger.exception("services_failed", extra={"retry_in_seconds": delay})
                app.state.services_error = exc
                if stop.wait(delay):
                    return
                delay = min(delay * 2, MAX_RETRY_SECONDS)
        if stop.is_set():  # shut down while loading
            services.close()
            return
        app.state.services = services
        app.state.services_error = None
        logger.info("services_loaded")

    def refresh_index() -> None:
        # A crawl (another process) stores songs; check now and then and rebuild.
        while not stop.wait(settings.index_check_minutes * 60):
            services = app.state.services
            if services is not None:
                try:
                    services.index.refresh_if_changed()
                except Exception:
                    logger.exception("index_refresh_failed")

    threading.Thread(target=load_services, name="services-loader", daemon=True).start()
    refresher = threading.Thread(target=refresh_index, name="index-refresh", daemon=True)
    refresher.start()
    app.state.refresh_thread = refresher
    logger.info("app_startup", extra={"environment": settings.environment})
    yield
    stop.set()
    refresher.join(timeout=5)
    if app.state.services is not None:
        app.state.services.close()
    app.state.engine.dispose()
    logger.info("app_shutdown")


def create_app(
    settings: Settings | None = None, services_factory: ServicesFactory | None = None
) -> FastAPI:
    """Build a FastAPI app. Tests pass their own Settings and a services factory with fakes."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.services_factory = services_factory or build_services
    app.state.map_cache = MapCache()
    app.dependency_overrides[get_settings] = lambda: settings

    # Innermost: a bug's 500 gets the error shape, and the CORS header from outside it.
    app.add_middleware(UnhandledErrorMiddleware)
    # Only the upload takes a body: cap every body before multipart parsing reads it.
    app.add_middleware(
        BodyLimitMiddleware, max_bytes=settings.upload_max_mb * MIB + FORM_OVERHEAD_BYTES
    )
    # Added after the body limit, so it wraps it: the site (another origin) can read
    # every answer, the body limit's 413 included.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(health.router, prefix="/api")
    app.include_router(search.router, prefix="/api")
    app.include_router(analyze.router, prefix="/api")
    app.include_router(recommendations.router, prefix="/api")
    app.include_router(map_route.router, prefix="/api")
    if settings.frontend_dist is not None:
        install_site(app, settings.frontend_dist)  # last: the API routes win
    else:
        # API on its own (Task 11, Azure): it sleeps when idle, so crawlers must not wake it.
        @app.get("/robots.txt", include_in_schema=False)
        def robots() -> PlainTextResponse:
            return PlainTextResponse("User-agent: *\nDisallow: /\n")

    if settings.trusted_proxies:
        # Added last, so it runs first: every limit sees the visitor, not the proxy.
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies)
    return app


app = create_app()
