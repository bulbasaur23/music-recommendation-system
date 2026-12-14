"""Application settings, read from environment variables (12-factor config).

Every value can be overridden with an env var prefixed ``MUSICREC_``,
e.g. ``MUSICREC_LOG_LEVEL=DEBUG``. Locally, a git-ignored ``.env`` file
(see ``.env.example``) supplies them; in production the host's secret store does.
Invalid values fail fast at startup instead of breaking later at runtime.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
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

    # Uploads
    max_upload_mb: int = Field(default=25, gt=0, le=100)

    # CORS: allowed browser origins (Vite dev server by default)
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Return one cached Settings instance (parsed once per process).

    Used as a FastAPI dependency, so tests can override it with
    ``app.dependency_overrides[get_settings] = lambda: Settings(...)``.
    """
    return Settings()
