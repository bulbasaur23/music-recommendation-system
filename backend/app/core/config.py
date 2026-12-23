"""Application settings, read from environment variables (12-factor config).

Every value can be overridden with an env var prefixed ``MUSICREC_``,
e.g. ``MUSICREC_LOG_LEVEL=DEBUG``. Locally, a git-ignored ``.env`` file
(see ``.env.example``) supplies them; in production the host's secret store does.
Invalid values fail fast at startup instead of breaking later at runtime.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MUSICREC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Music Recommendation System"
    environment: Literal["local", "test", "production"] = "local"
    # The commit this process runs (Task 11: the deploy sets it and waits until /api/ready names it)
    release: str = ""
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    # Postgres (local docker-compose maps container 5432 -> host 5435)
    database_url: str = "postgresql+psycopg://musicrec:musicrec@localhost:5435/musicrec"

    # iTunes
    itunes_country: str = Field(default="US", min_length=2, max_length=2)
    itunes_api_base: str = "https://itunes.apple.com"
    itunes_requests_per_minute: int = Field(default=20, gt=0)
    itunes_burst: int = Field(default=3, ge=1)  # token bucket capacity
    itunes_max_attempts: int = Field(default=4, ge=1, le=10)  # incl. the first try
    itunes_timeout_seconds: float = Field(default=15.0, gt=0)
    itunes_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    max_preview_mb: int = Field(default=10, gt=0, le=50)

    # CLAP (Task 5). Revision = a commit hash, pinned for reproducibility and supply-chain safety
    clap_model_id: str = "laion/clap-htsat-fused"
    clap_model_revision: str = Field(  # a full commit hash, never a branch like "main"
        default="365dea6ef167def6676140ed93bbc43f84dabb28", pattern=r"^[0-9a-f]{40}$"
    )
    clap_batch_size: int = Field(default=8, ge=1, le=64)
    clap_num_threads: int | None = Field(default=None, ge=1)  # None = torch default

    # Worker / crawl (Task 7)
    worker_concurrency: int = Field(default=4, ge=1, le=8)  # parallel downloads (<= DB pool)
    crawl_chart_size: int = Field(default=100, ge=1, le=200)  # songs read per genre chart
    failure_backoff_days: float = Field(default=1.0, gt=0)  # 1st retry wait; doubles each time
    failure_backoff_max_days: float = Field(default=30.0, gt=0)
    stale_run_hours: float = Field(default=2.0, gt=0)  # "running" longer than this = dead

    # Stores whose genre charts the crawl reads: English-speaking markets (Task 8b: US +
    # UK; CA, AU, IE, NZ added 2026-12-17, roughly doubling the artists the crawl finds).
    # Chart songs are looked up in itunes_country's store (US), which carries ~90% of them.
    chart_countries: list[str] = Field(default=["US", "GB", "CA", "AU", "IE", "NZ"], min_length=1)

    # Catalog growth and retention (Task 8b). Every threshold is a setting so it can be
    # tuned without a code change; the defaults are the decisions in the 8b design.
    # songs; ~5.1 KB each since CLAP is halfvec (8c). Eviction keeps 72k-76k => <= ~390 MB.
    catalog_cap: int = Field(default=80_000, gt=0)
    evict_start_fraction: float = Field(default=0.95, gt=0, le=1)  # evict above 95% of cap
    evict_target_fraction: float = Field(default=0.90, gt=0, le=1)  # ... down to 90%
    famous_top_songs: int = Field(default=50, gt=0)  # back-catalog depth, famous artists
    other_top_songs: int = Field(default=20, gt=0)  # ... everyone else (10 until 2026-12-17)
    release_check_days_famous: int = Field(default=1, gt=0)
    release_check_days_other: int = Field(default=7, gt=0)
    release_check_days_inactive: int = Field(default=30, gt=0)
    inactive_after_days: int = Field(default=365, gt=0)  # no release this long = inactive
    new_artist_release_window_days: int = Field(default=90, gt=0)  # 1st check: only this new
    protect_recent_release_days: int = Field(default=90, gt=0)
    protect_charted_days: int = Field(default=14, gt=0)
    protect_user_add_days: int = Field(default=30, gt=0)
    protect_famous_top_songs: int = Field(default=10, gt=0)  # never evicted
    backfill_recheck_days: int = Field(default=30, gt=0)
    evicted_cooldown_days: int = Field(default=180, gt=0)  # back catalog won't re-add sooner
    min_track_seconds: int = Field(default=60, gt=0)  # shorter = intro/skit, skipped
    plan_max_requests: int = Field(default=60, gt=0)  # iTunes calls for artist planning

    # Song map (Task 10): songs /api/map sends (protected songs first, then a stable mix)
    map_sample_size: int = Field(default=3000, ge=100, le=20_000)
    # Share of each run kept for chart songs: they are offered only while they chart,
    # while a new release cut by the limit waits for the next crawl. Unused -> others.
    chart_share: float = Field(default=0.25, ge=0, le=1)
    db_size_budget_mb: int = Field(default=500, gt=0)  # Supabase free tier

    # API (Task 9): limits for a small shared CPU
    search_min_catalog_matches: int = Field(default=5, gt=0)  # fewer -> also ask iTunes
    analysis_max_waiting: int = Field(default=3, ge=0)  # beyond 1 running + this: "busy"
    visitor_analyses_per_minute: int = Field(default=5, gt=0)  # per client IP
    analysis_cache_ttl_minutes: float = Field(default=60, gt=0)  # unstored songs/uploads
    analysis_cache_max: int = Field(default=500, gt=0)
    upload_max_mb: int = Field(default=25, gt=0, le=100)
    index_check_minutes: float = Field(default=10, gt=0)  # did a crawl add songs?
    # iTunes on the request path (final review): the 20/min budget is shared by everyone
    visitor_itunes_per_minute: int = Field(default=10, gt=0)  # searches/lookups per IP
    api_itunes_max_wait_seconds: float = Field(default=3, gt=0)  # else "unavailable"
    preview_recheck_hours: float = Field(default=24, gt=0)  # a song with no preview
    services_retry_seconds: float = Field(default=30, gt=0)  # failed startup load, doubling

    # CORS: allowed browser origins (Vite dev server by default)
    cors_origins: list[str] = ["http://localhost:5173"]

    # Production (Task 11)
    # The built React site (frontend/dist). Unset = API only (local dev uses Vite).
    frontend_dist: Path | None = None
    # Proxies whose X-Forwarded-For is believed (deploy.yml sets Azure's ingress);
    # empty = believe nobody.
    trusted_proxies: list[str] = []
    # DB connections kept per process: app + crawl together must fit the Supabase pooler.
    db_pool_size: int = Field(default=5, ge=1, le=20)
    db_max_overflow: int = Field(default=5, ge=0, le=20)

    @model_validator(mode="after")
    def _eviction_band_is_ordered(self) -> "Settings":
        if self.evict_target_fraction >= self.evict_start_fraction:
            raise ValueError("evict_target_fraction must be below evict_start_fraction")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return one cached Settings instance (parsed once per process).

    Used as a FastAPI dependency, so tests can override it with
    ``app.dependency_overrides[get_settings] = lambda: Settings(...)``.
    """
    return Settings()
