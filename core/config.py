"""Application configuration using pydantic-settings."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+psycopg2://music_rec_user:music_rec_pass@localhost:5432/music_rec"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # CLAP Model
    CLAP_MODEL_ID: str = "laion/larger_clap_general"
    DEVICE: str = "cpu"  # cpu or cuda

    # API
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000

    # iTunes API
    ITUNES_BASE_URL: str = "https://itunes.apple.com/search"
    ITUNES_CACHE_TTL: int = 86400  # 24 hours

    # Rate Limiting
    RATE_LIMIT_REQUESTS: int = 60
    RATE_LIMIT_WINDOW: int = 60  # seconds

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # Preview storage
    PREVIEW_STORAGE_PATH: str = "./previews"

    class Config:
        env_file = ".env"


settings = Settings()